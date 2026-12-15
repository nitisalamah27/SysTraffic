"""Worker: video CCTV -> YOLOv9 + BoT-SORT -> homografi -> TTC/PET.

Berjalan otomatis di thread terpisah saat server start. Hasilnya dua hal:
  1) frame video yang SUDAH digambari bounding box (disajikan sebagai stream MJPEG di /api/video)
  2) snapshot metrik risiko per frame (disajikan lewat WebSocket /ws/live)
Video TIDAK diunggah lewat web: cukup taruh di backend/video/ (atau set SOURCE)."""
import glob, os, time, threading
import cv2
import numpy as np
from ssm_core import (SpatialCalibrator, SSMPipeline, ekstrak_deteksi, hitung_pet,
                      TITIK_JALAN_PIXEL, DIMENSI_JALAN_M, PIXEL_PER_METER, OFFSET_BEV,
                      ZONA_UTURN_PIXEL, TTC_KRITIS, TTC_WASPADA, CONF, IMGSZ)

BASE = os.path.dirname(os.path.abspath(__file__))
BOBOT = os.getenv('BOBOT', os.path.join(BASE, 'best_yolov9_traffic_v2.pt'))
MAX_FRAMES = int(os.getenv('MAX_FRAMES', '0'))        # 0 = seluruh video; 1000 = sama seperti notebook
LOOP = os.getenv('LOOP', '1') != '0'                  # video diputar ulang terus
LEBAR_STREAM = int(os.getenv('LEBAR_STREAM', '960'))  # lebar frame ke browser (px); kecil = ringan
KUALITAS_JPG = int(os.getenv('KUALITAS_JPG', '75'))

# Warna BGR (OpenCV). Tiap warna dijelaskan lewat legenda di dashboard.
WARNA = {'STRAIGHT': (80, 175, 76), 'TURNING': (0, 200, 255), 'U_TURN': (200, 60, 170),
         'KONFLIK': (59, 57, 229), 'LUAR_ROI': (170, 170, 170), 'ROI': (235, 130, 40)}


def cari_video():
    """SOURCE (path .mp4 / url rtsp://) bila diset; kalau tidak, video pertama di backend/video/."""
    env = os.getenv('SOURCE')
    if env:
        return env
    for folder in (os.path.join(BASE, 'video'), BASE):
        for ext in ('mp4', 'mov', 'avi', 'mkv'):
            cari = sorted(glob.glob(os.path.join(folder, f'*.{ext}')))
            if cari:
                return cari[0]
    return None


def _skor_risiko(near, warn):
    """Skor 0-99 untuk cincin risiko di dashboard (heuristik tampilan, bukan keluaran notebook)."""
    return min(99, 25 + near * 28 + warn * 12)


class Engine(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.status, self.pesan = 'memuat', 'Menyiapkan model…'
        self.snapshot = self._kosong()
        self.df_ttc = None
        self.df_pet = None
        self.jpg, self.jpg_id = None, 0
        self.diag = {}
        self.fps = 30.0
        self.source = None
        self.kal = SpatialCalibrator(TITIK_JALAN_PIXEL, DIMENSI_JALAN_M, PIXEL_PER_METER, OFFSET_BEV)

    def _kosong(self):
        return {'status': self.status, 'pesan': self.pesan, 'frame': -1, 'total_frame': 0, 'fps': 0,
                'waktu_s': 0, 'video': '', 'objs': [], 'pairs': [], 'near': 0, 'warn': 0,
                'skor': 0, 'ttc_min': None,
                'rekap': {'near_miss': 0, 'waspada': 0, 'uturn': 0, 'pet': 0}}

    def _set_status(self, status, pesan=''):
        self.status, self.pesan = status, pesan
        with self.lock:
            self.snapshot = {**self.snapshot, 'status': status, 'pesan': pesan}

    # ------------------------------------------------------------------
    def run(self):
        self.source = cari_video()
        if not os.path.exists(BOBOT):
            return self._set_status('tanpa_bobot', f'Bobot model tidak ditemukan: {BOBOT}')
        if self.source is None:
            return self._set_status('tanpa_video', 'Tidak ada video. Taruh file .mp4 di backend/video/ atau set SOURCE.')
        if not self.source.startswith(('rtsp', 'http')) and not os.path.exists(self.source):
            return self._set_status('tanpa_video', f'Video tidak ditemukan: {self.source}')
        try:
            self._loop()
        except Exception as ex:                    # tampilkan penyebab di terminal & dashboard, API tetap hidup
            print(f'[ENGINE BERHENTI] {type(ex).__name__}: {ex}')
            self._set_status('error', f'{type(ex).__name__}: {ex}')
            raise

    def _loop(self):
        from ultralytics import YOLO          # import lazy agar API tetap bisa start tanpa GPU
        self._set_status('memuat', 'Memuat model YOLOv9…')
        model = YOLO(BOBOT)
        nama = os.path.basename(self.source)
        live = self.source.startswith(('rtsp', 'http'))
        while True:
            cap = cv2.VideoCapture(self.source)
            if not cap.isOpened():
                return self._set_status('error', f'Video tidak bisa dibuka (rusak / codec): {self.source}')
            self.fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            if MAX_FRAMES:
                total = min(total, MAX_FRAMES) if total else MAX_FRAMES
            cap.release()
            pipe = SSMPipeline(self.kal, self.fps, ZONA_UTURN_PIXEL)
            self.status, self.pesan = 'jalan', ''
            t0 = time.time()
            for k, r in enumerate(model.track(source=self.source, tracker='botsort.yaml', stream=True,
                                              conf=CONF, imgsz=IMGSZ, verbose=False)):
                if MAX_FRAMES and k >= MAX_FRAMES:
                    break
                pipe.process_frame(ekstrak_deteksi(r), k)
                self._publish(pipe, k, r, total, nama)
                if not live:                       # jaga kecepatan real-time untuk file
                    time.sleep(max(0, k / self.fps - (time.time() - t0)))
            if live or not LOOP:
                return self._set_status('selesai', 'Video selesai diputar.')
            time.sleep(0.5)                        # putar ulang dari awal, analisis dihitung ulang

    # ------------------------------------------------------------------
    def _gambar(self, r, pipe, k):
        """Frame asli + bounding box SEMUA deteksi. Objek di dalam ROI diberi warna menurut gerak
        (lurus/belok/U-turn); objek yang sedang berkonflik (TTC <= 3 dtk) berwarna merah."""
        img = r.orig_img
        h0, w0 = img.shape[:2]
        s = min(1.0, LEBAR_STREAM / w0)
        img = cv2.resize(img, (int(w0 * s), int(h0 * s)), interpolation=cv2.INTER_AREA) if s < 1 else img.copy()
        tb = max(1, img.shape[1] // 640)           # tebal garis mengikuti resolusi keluaran
        fs = max(0.4, img.shape[1] / 1800)
        trks = pipe.tracker.tracks
        konflik = {}
        for a, b, t in pipe.konflik.terkini:
            konflik[a] = min(konflik.get(a, 9), t); konflik[b] = min(konflik.get(b, 9), t)

        cv2.polylines(img, [(pipe.kal._roi * s).astype(np.int32)], True, WARNA['ROI'], tb)
        if r.boxes is not None and r.boxes.id is not None:
            xyxy = r.boxes.xyxy.cpu().numpy() * s
            ids = r.boxes.id.int().cpu().tolist()
            cls = r.boxes.cls.int().cpu().tolist()
            for (x1, y1, x2, y2), i, c in zip(xyxy, ids, cls):
                t = trks.get(i)
                if t is not None and t['last_frame'] == k:
                    teks = f"{i} {t['kelas']} {t['speed_kmh']:.0f}km/j"
                    warna = WARNA['KONFLIK'] if i in konflik else WARNA[t['status']]
                    tebal = tb * 2 if i in konflik else tb
                else:                               # terdeteksi tetapi di luar area terkalibrasi
                    warna, teks, tebal = WARNA['LUAR_ROI'], f'{i} {r.names[c]}', tb
                p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
                cv2.rectangle(img, p1, p2, warna, tebal)
                (tw, th), _ = cv2.getTextSize(teks, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
                y0 = max(th + 4, p1[1])
                cv2.rectangle(img, (p1[0], y0 - th - 4), (p1[0] + tw + 4, y0), warna, -1)
                cv2.putText(img, teks, (p1[0] + 2, y0 - 3), cv2.FONT_HERSHEY_SIMPLEX, fs,
                            (255, 255, 255), 1, cv2.LINE_AA)
        for a, b, ttc in pipe.konflik.terkini:      # garis konflik + nilai TTC
            pa, pb = trks[a]['pix'][-1], trks[b]['pix'][-1]
            pa, pb = (int(pa[0] * s), int(pa[1] * s)), (int(pb[0] * s), int(pb[1] * s))
            cv2.line(img, pa, pb, WARNA['KONFLIK'], tb * 2)
            cv2.putText(img, f'TTC {ttc:.1f}s', ((pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2 - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, fs * 1.4, WARNA['KONFLIK'], 2, cv2.LINE_AA)
        return img

    def _publish(self, pipe, k, r, total, nama):
        trks = pipe.tracker.tracks
        ttc = {}
        for a, b, t in pipe.konflik.terkini:
            ttc[a] = min(ttc.get(a, 9), t); ttc[b] = min(ttc.get(b, 9), t)
        objs = [{'id': i, 'k': t['kelas'], 'kmh': round(t['speed_kmh'], 1), 'status': t['status'],
                 'ttc': round(ttc[i], 2) if i in ttc else None}
                for i, t in trks.items() if t['last_frame'] == k]
        near = sum(1 for v in ttc.values() if v <= TTC_KRITIS)
        warn = sum(1 for v in ttc.values() if TTC_KRITIS < v <= TTC_WASPADA)
        nm = sum(1 for s in pipe.konflik.pasangan.values()
                 if s['ttc_min'] != float('inf') and s['ttc_min'] <= TTC_KRITIS)
        wp = sum(1 for s in pipe.konflik.pasangan.values()
                 if s['ttc_min'] != float('inf') and s['ttc_min'] > TTC_KRITIS)
        ok, buf = cv2.imencode('.jpg', self._gambar(r, pipe, k), [cv2.IMWRITE_JPEG_QUALITY, KUALITAS_JPG])
        snap = {'status': 'jalan', 'pesan': '', 'frame': k, 'total_frame': total, 'fps': round(self.fps, 1),
                'waktu_s': round(k / self.fps, 1), 'video': nama, 'objs': objs,
                'pairs': [[a, b, round(t, 2)] for a, b, t in pipe.konflik.terkini],
                'near': near, 'warn': warn, 'skor': _skor_risiko(near, warn),
                'ttc_min': round(min(ttc.values()), 2) if ttc else None,
                'rekap': {'near_miss': nm, 'waspada': wp,
                          'uturn': sum(1 for t in trks.values() if t['pernah_uturn']),
                          'pet': 0 if self.df_pet is None else len(self.df_pet)}}
        with self.lock:
            self.snapshot = snap
            if ok:
                self.jpg = buf.tobytes()
                self.jpg_id += 1
            if k % 15 == 0:                                # rekap konflik tidak perlu tiap frame
                self.df_ttc = pipe.konflik.ke_dataframe(self.fps)
                self.df_pet = hitung_pet(pipe.tracker, self.fps)
                pj = sorted(len(t['frames']) for t in trks.values())
                # indikator kualitas tracking (ID terpecah -> konflik ganda)
                self.diag = {'id_unik': len(pipe.id_terlihat), 'id_di_roi': len(pj),
                             'median_panjang_lintasan': pj[len(pj) // 2] if pj else 0,
                             'lintasan_pendek': sum(p < 5 for p in pj)}


engine = Engine()

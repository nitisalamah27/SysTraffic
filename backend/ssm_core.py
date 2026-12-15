"""Inti SSM SysTraffic: diekstrak dari notebook Traffic_Violation_Kelompok_3 (versi terbaru).
Kalibrasi homografi -> trajektori -> TTC/PET. Tanpa dependensi Colab/matplotlib.
Parameter di bawah = sel KONFIGURASI notebook; ubah di notebook lalu samakan di sini."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import cv2

# --- Kalibrasi (urutan: kiri-atas, kanan-atas, kanan-bawah, kiri-bawah) ---
TITIK_JALAN_PIXEL = [(300, 200), (600, 200), (1400, 1000), (0, 1000)]
DIMENSI_JALAN_M = [12.0, 40.0]   # (W_r, L_r) meter; estimasi, ukur ulang bila bisa
PIXEL_PER_METER, OFFSET_BEV = 20, 100
# --- Deteksi ---
IMGSZ, CONF = 640, 0.30
# --- Kinematika & SSM ---
VEL_WINDOW, MIN_OBS, V_MAX_KMH = 5, 5, 120.0
TTC_KRITIS, TTC_WASPADA, R_TABRAKAN_M = 1.5, 3.0, 1.5
V_REL_MIN, MIN_PERSIST = 0.5, 10
PET_MAX_S, R_PET_M, SUDUT_PET_MIN, SUDUT_PET_MAX = 2.0, 2.0, 30.0, 150.0
KELAS_VRU = {'orang', 'sepeda', 'motor'}
BASELINE_ARAH_M = 2.0
SUDUT_BELOK, SUDUT_UTURN, SUDUT_UTURN_ZONA = 45.0, 90.0, 60.0
ZONA_UTURN_PIXEL = TITIK_JALAN_PIXEL


class SpatialCalibrator:
    def __init__(self, src_points, dimensi_jalan_meter, pixel_per_meter=20, offset=100):
        self.src_points = np.float32(src_points)
        self.W_r, self.L_r = dimensi_jalan_meter
        self.pixel_per_meter = pixel_per_meter
        self.offset = offset

        # PERBAIKAN 1: Urutan dst_points disamakan persis dengan src_points
        # [0,0] (Kiri-Atas), [W,0] (Kanan-Atas), [W,L] (Kanan-Bawah), [0,L] (Kiri-Bawah)
        self.dst_points = np.float32([
            [0, 0],
            [self.W_r, 0],
            [self.W_r, self.L_r],
            [0, self.L_r]
        ])

        self.H = cv2.getPerspectiveTransform(self.src_points, self.dst_points)
        self.H_inv = np.linalg.inv(self.H)

        # Matriks transformasi untuk gambar Tampak Atas (BEV)
        dst_bev = np.float32([
            [offset, offset],
            [offset + self.W_r * pixel_per_meter, offset],
            [offset + self.W_r * pixel_per_meter, offset + self.L_r * pixel_per_meter],
            [offset, offset + self.L_r * pixel_per_meter]
        ])
        self.H_bev = cv2.getPerspectiveTransform(self.src_points, dst_bev)

        # PERBAIKAN 2: Poligon ROI dihubungkan secara melingkar berurutan (0 -> 1 -> 2 -> 3)
        self._roi = self.src_points.reshape(-1, 1, 2)

    def piksel_ke_meter(self, x, y):
        pt = np.array([[[x, y]]], dtype=np.float32)
        X, Y = cv2.perspectiveTransform(pt, self.H)[0, 0]
        return float(X), float(Y)

    def meter_ke_piksel(self, X, Y):
        pt = np.array([[[X, Y]]], dtype=np.float32)
        x, y = cv2.perspectiveTransform(pt, self.H_inv)[0, 0]
        return float(x), float(y)

    def dalam_roi(self, x, y, margin_px=0):
        return cv2.pointPolygonTest(self._roi, (float(x), float(y)), True) >= -margin_px

    def gambar_bev(self, image):
        w = int(2 * self.offset + self.W_r * self.pixel_per_meter)
        h = int(2 * self.offset + self.L_r * self.pixel_per_meter)
        return cv2.warpPerspective(image, self.H_bev, (w, h))


# ==============================================================================
# MODUL 6: TRAJEKTORI SPASIOTEMPORAL (Form E.4 dan E.5)
# ==============================================================================
def _selisih_sudut(a, b):
    """Selisih sudut a - b dalam derajat, dinormalisasi ke [-180, 180]."""
    return (a - b + 180.0) % 360.0 - 180.0


class TrajectoryTracker:
    """
    Menyimpan lintasan tiap ID (posisi meter + piksel) dan menghitung:
      v_i(t)  = (P_k - P_(k-n)) / ((k - (k-n)) * dt)          [m/s]   (Form E.4)
      v_kmh   = |v_i| * 3,6
    Rata-rata kecepatan per-frame selama n langkah sama dengan selisih posisi dibagi
    waktu total (teleskop), jadi ini setara moving average yang dipakai sebelumnya,
    tetapi tetap berupa VEKTOR sehingga bisa dipakai untuk TTC vektor (Form E.6).
    Selang waktu memakai (k - k_prev) * dt agar frame yang terlewat tetap benar.
    """

    def __init__(self, fps, vel_window=5, min_obs=5, v_max_kmh=120.0,
                 baseline_arah_m=2.0, zona_uturn_m=None):
        self.fps = fps
        self.dt = 1.0 / fps
        self.vel_window = vel_window
        self.min_obs = min_obs
        self.v_max_kmh = v_max_kmh
        self.baseline_arah_m = baseline_arah_m
        self.zona_uturn = (None if zona_uturn_m is None
                           else np.float32(zona_uturn_m).reshape(-1, 1, 2))
        self.tracks = {}

    # ------------------------------------------------------------------
    def update(self, track_id, kelas, pixel, xy_m, frame_idx):
        t = self.tracks.get(track_id)
        if t is None:
            t = {'kelas_hitung': {}, 'kelas': kelas, 'frames': [], 'xy': [], 'pix': [],
                 'vel': None, 'speed_kmh': 0.0, 'last_frame': frame_idx,
                 'last_heading': None, 'turn_total': 0.0,
                 'status': 'STRAIGHT', 'pernah_uturn': False}
            self.tracks[track_id] = t

        t['kelas_hitung'][kelas] = t['kelas_hitung'].get(kelas, 0) + 1
        t['kelas'] = max(t['kelas_hitung'], key=t['kelas_hitung'].get)   # kelas modus, tahan flicker
        t['frames'].append(frame_idx)
        t['xy'].append((float(xy_m[0]), float(xy_m[1])))
        t['pix'].append((float(pixel[0]), float(pixel[1])))
        t['last_frame'] = frame_idx

        self._hitung_kecepatan(t)
        self._perbarui_status(t)
        return t

    # ------------------------------------------------------------------
    def _hitung_kecepatan(self, t):
        t['vel'] = None
        n = len(t['frames'])
        if n < self.min_obs:
            return
        k_ref = max(0, n - 1 - self.vel_window)
        f0, f1 = t['frames'][k_ref], t['frames'][-1]
        if f1 - f0 > 2 * self.vel_window:          # ada gap deteksi, jendela tidak representatif
            return
        dt_span = (f1 - f0) * self.dt              # Delta t_i = (k - k_prev) * dt
        (x0, y0), (x1, y1) = t['xy'][k_ref], t['xy'][-1]
        vx, vy = (x1 - x0) / dt_span, (y1 - y0) / dt_span
        t['speed_kmh'] = math.hypot(vx, vy) * 3.6
        if t['speed_kmh'] <= self.v_max_kmh:       # plausibility check
            t['vel'] = (vx, vy)

    def _arah_sekarang(self, t):
        """Arah gerak (derajat) dari titik >= baseline_arah_m di belakang; None bila belum cukup."""
        x1, y1 = t['xy'][-1]
        for (x0, y0) in reversed(t['xy'][:-1]):
            if math.hypot(x1 - x0, y1 - y0) >= self.baseline_arah_m:
                return math.degrees(math.atan2(y1 - y0, x1 - x0))
        return None

    def _perbarui_status(self, t):
        """
        Klasifikasi gerak (pelengkap, bukan bagian TTC pada Form):
        akumulasi perubahan arah sepanjang lintasan di dalam ROI.
        Ambang adalah heuristik dan perlu dicek manual pada sampel video.
        """
        h = self._arah_sekarang(t)
        if h is None:
            return
        if t['last_heading'] is not None:
            t['turn_total'] += _selisih_sudut(h, t['last_heading'])
        t['last_heading'] = h

        total = abs(t['turn_total'])
        di_zona = False
        if self.zona_uturn is not None:
            di_zona = cv2.pointPolygonTest(self.zona_uturn, t['xy'][-1], False) >= 0
        if total >= SUDUT_UTURN or (di_zona and total >= SUDUT_UTURN_ZONA):
            t['status'] = 'U_TURN'
            t['pernah_uturn'] = True
        elif total >= SUDUT_BELOK:
            t['status'] = 'TURNING'
        else:
            t['status'] = 'STRAIGHT'

# ==============================================================================
# MODUL 7: SURROGATE SAFETY MEASURES
#   TTC (Form E.6, indikator E.h)  : dipakai untuk konflik per-frame
#   PET (Ref. 1, 2, 17)            : pelengkap, dihitung setelah lintasan lengkap
# ==============================================================================
def hitung_ttc(p_i, v_i, p_j, v_j, v_rel_min=0.5):
    """
    TTC_ij = -(d_ij . v_rel) / ||v_rel||^2     (Form E.6)
    dengan d_ij = P_i - P_j dan v_rel = v_i - v_j.

    Ini waktu menuju jarak terdekat kedua titik bila keduanya mempertahankan
    kecepatan sekarang. Agar bermakna sebagai waktu menuju TABRAKAN, jarak pada
    saat itu (d_min) juga dikembalikan dan harus dibatasi oleh pemanggil.

    Return (ttc, d_min) atau None bila tidak saling mendekat / kecepatan relatif ~ 0.
    """
    dx, dy = p_i[0] - p_j[0], p_i[1] - p_j[1]
    vx, vy = v_i[0] - v_j[0], v_i[1] - v_j[1]
    v2 = vx * vx + vy * vy
    if math.sqrt(v2) < v_rel_min:
        return None
    ttc = -(dx * vx + dy * vy) / v2
    if ttc <= 0:                                   # saling menjauh
        return None
    d_min = math.hypot(dx + vx * ttc, dy + vy * ttc)
    return ttc, d_min


class ConflictManagerSSM:
    """Evaluasi TTC untuk semua pasangan objek yang TERLIHAT pada frame saat ini."""

    def __init__(self, ttc_kritis=1.5, ttc_waspada=3.0, r_tabrakan_m=2.0,
                 v_rel_min=0.5, min_persist=3, kelas_vru=KELAS_VRU):
        self.ttc_kritis = ttc_kritis
        self.ttc_waspada = ttc_waspada
        self.r_tabrakan = r_tabrakan_m
        self.v_rel_min = v_rel_min
        self.min_persist = min_persist
        self.kelas_vru = kelas_vru
        self.pasangan = {}          # (id_a, id_b) -> status satu konflik
        self.terkini = []           # konflik terkonfirmasi pada frame terakhir (untuk overlay)

    def evaluate(self, tracker, frame_idx):
        self.terkini = []
        aktif = sorted(i for i, t in tracker.tracks.items()
                       if t['last_frame'] == frame_idx and t['vel'] is not None)
        for m in range(len(aktif)):
            for n in range(m + 1, len(aktif)):
                a, b = aktif[m], aktif[n]
                ta, tb = tracker.tracks[a], tracker.tracks[b]
                if ta['kelas'] == 'orang' and tb['kelas'] == 'orang':
                    continue                                  # TTC antar-pejalan tidak bermakna
                hasil = hitung_ttc(ta['xy'][-1], ta['vel'], tb['xy'][-1], tb['vel'], self.v_rel_min)
                if hasil is None:
                    continue
                ttc, d_min = hasil
                if ttc <= self.ttc_waspada and d_min <= self.r_tabrakan:
                    self._catat(a, b, ta, tb, ttc, d_min, frame_idx)

    def _catat(self, a, b, ta, tb, ttc, d_min, frame_idx):
        s = self.pasangan.get((a, b))
        if s is None:
            s = {'id_a': a, 'id_b': b, 'streak': 0, 'last_flag': -10, 'n_frame': 0,
                 'ttc_min': float('inf')}
            self.pasangan[(a, b)] = s
        s['streak'] = s['streak'] + 1 if s['last_flag'] == frame_idx - 1 else 1
        s['last_flag'] = frame_idx
        s['n_frame'] += 1
        if s['streak'] < self.min_persist:
            return                                            # belum terkonfirmasi, anggap noise
        self.terkini.append((a, b, ttc))
        if ttc < s['ttc_min']:
            xa, ya = ta['xy'][-1]
            xb, yb = tb['xy'][-1]
            s.update(ttc_min=ttc, d_min=d_min, frame_min=frame_idx,
                     kelas_a=ta['kelas'], kelas_b=tb['kelas'],
                     status_a=ta['status'], status_b=tb['status'],
                     speed_a=ta['speed_kmh'], speed_b=tb['speed_kmh'],
                     x_m=(xa + xb) / 2, y_m=(ya + yb) / 2)

    def ke_dataframe(self, fps):
        baris = []
        for s in self.pasangan.values():
            if s['ttc_min'] == float('inf'):
                continue                                      # tidak pernah terkonfirmasi
            vru = s['kelas_a'] in self.kelas_vru or s['kelas_b'] in self.kelas_vru
            baris.append({
                'id_a': s['id_a'], 'id_b': s['id_b'],
                'kelas_a': s['kelas_a'], 'kelas_b': s['kelas_b'],
                'frame': s['frame_min'], 'waktu_s': round(s['frame_min'] / fps, 2),
                'ttc_min_s': round(s['ttc_min'], 2), 'jarak_min_m': round(s['d_min'], 2),
                'kecepatan_a_kmh': round(s['speed_a'], 1), 'kecepatan_b_kmh': round(s['speed_b'], 1),
                'status_a': s['status_a'], 'status_b': s['status_b'],
                'melibatkan_vru': vru,
                'melibatkan_uturn': 'U_TURN' in (s['status_a'], s['status_b']),
                'durasi_frame': s['n_frame'],
                'x_m': round(s['x_m'], 2), 'y_m': round(s['y_m'], 2),
                'tingkat': 'NEAR_MISS' if s['ttc_min'] <= self.ttc_kritis else 'WASPADA',
            })
        kolom = ['id_a', 'id_b', 'kelas_a', 'kelas_b', 'frame', 'waktu_s', 'ttc_min_s',
                 'jarak_min_m', 'kecepatan_a_kmh', 'kecepatan_b_kmh', 'status_a', 'status_b',
                 'melibatkan_vru', 'melibatkan_uturn', 'durasi_frame', 'x_m', 'y_m', 'tingkat']
        df = pd.DataFrame(baris, columns=kolom)
        return df.sort_values('ttc_min_s').reset_index(drop=True)


def _arah_lokal(xy, idx, k=5):
    a, b = xy[max(0, idx - k)], xy[min(len(xy) - 1, idx + k)]
    if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.5:
        return None
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def hitung_pet(tracker, fps, pet_max_s=2.0, r_pet_m=2.0, sudut_min=30.0, sudut_max=150.0,
               min_obs=10, min_panjang_m=3.0):
    """
    PET (Post-Encroachment Time) pada titik lintasan yang saling berpotongan:
    PET = |t_a - t_b| di titik terdekat kedua lintasan (Ref. 1, 2, 17).
    Hanya pasangan yang melibatkan kendaraan U_TURN, dengan sudut pertemuan
    sudut_min..sudut_max (crossing). Rear-end ditangani TTC (Ref. 17).
    """
    kandidat = {}
    for tid, t in tracker.tracks.items():
        if len(t['frames']) < min_obs:
            continue
        xy = np.array(t['xy'])
        if np.linalg.norm(np.diff(xy, axis=0), axis=1).sum() < min_panjang_m:
            continue
        kandidat[tid] = (np.array(t['frames']) / fps, xy, t)

    ids = sorted(kandidat)
    hasil = []
    for m in range(len(ids)):
        for n in range(m + 1, len(ids)):
            ia, ib = ids[m], ids[n]
            ta, xa, tra = kandidat[ia]
            tb, xb, trb = kandidat[ib]
            if not (tra['pernah_uturn'] or trb['pernah_uturn']):
                continue
            if max(0.0, max(ta[0], tb[0]) - min(ta[-1], tb[-1])) > pet_max_s:
                continue                                            # rentang waktu terlalu berjauhan
            D = np.linalg.norm(xa[:, None, :] - xb[None, :, :], axis=2)
            p, q = np.unravel_index(np.argmin(D), D.shape)
            if D[p, q] > r_pet_m:
                continue
            ha, hb = _arah_lokal(xa, p), _arah_lokal(xb, q)
            if ha is None or hb is None:
                continue
            sudut = abs(_selisih_sudut(ha, hb))
            if not (sudut_min <= sudut <= sudut_max):
                continue
            pet = abs(ta[p] - tb[q])
            if pet <= pet_max_s:
                hasil.append({'id_a': ia, 'id_b': ib, 'kelas_a': tra['kelas'], 'kelas_b': trb['kelas'],
                              'pet_s': round(pet, 2), 'jarak_m': round(float(D[p, q]), 2),
                              'sudut_deg': round(sudut, 1),
                              'x_m': round(float((xa[p, 0] + xb[q, 0]) / 2), 2),
                              'y_m': round(float((xa[p, 1] + xb[q, 1]) / 2), 2),
                              'tiba_pertama': ia if ta[p] < tb[q] else ib})
    kolom = ['id_a', 'id_b', 'kelas_a', 'kelas_b', 'pet_s', 'jarak_m', 'sudut_deg',
             'x_m', 'y_m', 'tiba_pertama']
    return pd.DataFrame(hasil, columns=kolom).sort_values('pet_s').reset_index(drop=True)

# ==============================================================================
# MODUL 4, 5, 8: DETEKSI + TRACKING -> METER -> TRAJEKTORI -> TTC -> OVERLAY
# ==============================================================================
class SSMPipeline:
    """Menyatukan kalibrator, tracker lintasan, dan evaluasi konflik. Dipakai per frame."""

    def __init__(self, kalibrator, fps, zona_uturn_pixel=None):
        zona_m = None
        if zona_uturn_pixel is not None:
            zona_m = [kalibrator.piksel_ke_meter(x, y) for x, y in zona_uturn_pixel]
        self.kal = kalibrator
        self.fps = fps
        self.tracker = TrajectoryTracker(fps, VEL_WINDOW, MIN_OBS, V_MAX_KMH,
                                         BASELINE_ARAH_M, zona_m)
        self.konflik = ConflictManagerSSM(TTC_KRITIS, TTC_WASPADA, R_TABRAKAN_M,
                                          V_REL_MIN, MIN_PERSIST, KELAS_VRU)
        self.id_terlihat = set()

    def process_frame(self, deteksi, frame_idx):
        """deteksi: list of {'id', 'kelas', 'pixel': (x, y)}; pixel = titik tengah-bawah bbox."""
        for d in deteksi:
            self.id_terlihat.add(d['id'])
            px, py = d['pixel']
            if not self.kal.dalam_roi(px, py):
                continue                                  # di luar area terkalibrasi
            self.tracker.update(d['id'], d['kelas'], (px, py),
                                self.kal.piksel_ke_meter(px, py), frame_idx)
        self.konflik.evaluate(self.tracker, frame_idx)


def ekstrak_deteksi(r):
    """Hasil satu frame Ultralytics -> list deteksi. p_i(t) = ((x1+x2)/2, y2) (Form D)."""
    if r.boxes is None or r.boxes.id is None:
        return []
    xyxy = r.boxes.xyxy.cpu().numpy()
    ids = r.boxes.id.int().cpu().tolist()
    cls = r.boxes.cls.int().cpu().tolist()
    return [{'id': i, 'kelas': r.names[c], 'pixel': ((b[0] + b[2]) / 2.0, b[3])}
            for b, i, c in zip(xyxy, ids, cls)]


WARNA_STATUS = {'STRAIGHT': (0, 200, 0), 'TURNING': (0, 200, 255), 'U_TURN': (0, 0, 255)}

def gambar_overlay(frame, pipe, frame_idx, riwayat_pix=15):
    """Semua gambar memakai koordinat PIKSEL (bukan meter)."""
    cv2.polylines(frame, [pipe.kal._roi.astype(np.int32)], True, (255, 0, 0), 2)
    trks = pipe.tracker.tracks
    for tid, t in trks.items():
        if t['last_frame'] != frame_idx:
            continue
        warna = WARNA_STATUS[t['status']]
        pts = np.int32(t['pix'][-riwayat_pix:]).reshape(-1, 1, 2)
        cv2.polylines(frame, [pts], False, warna, 2)
        x, y = map(int, t['pix'][-1])
        cv2.circle(frame, (x, y), 5, warna, -1)
        cv2.putText(frame, f"{tid} {t['kelas']} {t['speed_kmh']:.0f}km/j", (x + 6, y - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, warna, 1, cv2.LINE_AA)
    for a, b, ttc in pipe.konflik.terkini:
        pa, pb = trks[a]['pix'][-1], trks[b]['pix'][-1]
        cv2.line(frame, tuple(map(int, pa)), tuple(map(int, pb)), (0, 0, 255), 3)
        cv2.putText(frame, f"TTC {ttc:.1f}s", (int((pa[0] + pb[0]) / 2), int((pa[1] + pb[1]) / 2)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2, cv2.LINE_AA)
    n_event = sum(1 for s in pipe.konflik.pasangan.values() if s['ttc_min'] != float('inf'))
    cv2.putText(frame, f"frame {frame_idx} | konflik terkonfirmasi: {n_event}", (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


def siapkan_tracker_yaml(override, path='/content/botsort_kelompok3.yaml'):
    """BoT-SORT bawaan Ultralytics; override hanya bila kamu sengaja ingin menalanya."""
    if not override:
        return 'botsort.yaml'
    import yaml, ultralytics
    dasar = Path(ultralytics.__file__).parent / 'cfg' / 'trackers' / 'botsort.yaml'
    cfg = yaml.safe_load(dasar.read_text())
    cfg.update(override)
    Path(path).write_text(yaml.safe_dump(cfg))
    return path


def jalankan_analisis_video(video_path, kalibrator, bobot, video_keluar,
                            max_frames=None, conf=0.25, imgsz=640, tracker_override=None):
    from ultralytics import YOLO
    cap = cv2.VideoCapture(video_path)
    assert cap.isOpened(), f'Video tidak bisa dibuka: {video_path}'
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    pipe = SSMPipeline(kalibrator, fps, ZONA_UTURN_PIXEL)
    out = cv2.VideoWriter(video_keluar, cv2.VideoWriter_fourcc(*'mp4v'), fps, (W, H))
    hasil = YOLO(str(bobot)).track(source=video_path, tracker=siapkan_tracker_yaml(tracker_override),
                                   stream=True, conf=conf, imgsz=imgsz, verbose=False)
    n = 0
    for k, r in enumerate(hasil):
        if max_frames is not None and k >= max_frames:
            break
        pipe.process_frame(ekstrak_deteksi(r), k)
        out.write(gambar_overlay(r.orig_img.copy(), pipe, k))
        n = k + 1
        if n % 100 == 0:
            print(f'  {n} frame diproses')
    out.release()
    print(f'[OK] {n} frame diproses, fps = {fps:.1f}')
    return pipe, fps

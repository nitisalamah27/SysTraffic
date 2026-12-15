"""Laporan kejadian dari pengguna: teks + lokasi GPS + foto opsional."""
import os, time, uuid
import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from auth import current_user
from db import db

JENIS = {'Kecelakaan', 'Hampir tabrakan', 'Jalan rusak', 'Lainnya'}
UPLOAD = os.getenv('UPLOAD_DIR', 'uploads')
os.makedirs(UPLOAD, exist_ok=True)
MAX_FOTO, MAX_PER_JAM = 5 * 1024 * 1024, 10
router = APIRouter(prefix='/api/reports')


def simpan_foto(data: bytes) -> str:
    """Validasi bahwa file benar-benar gambar, kecilkan, lalu simpan ulang sebagai JPEG.
    Menyimpan ulang membuang metadata EXIF (termasuk koordinat GPS & info perangkat)."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(422, 'File bukan gambar yang valid')
    h, w = img.shape[:2]
    if max(h, w) > 1280:
        k = 1280 / max(h, w)
        img = cv2.resize(img, (int(w * k), int(h * k)))
    nama = uuid.uuid4().hex + '.jpg'                    # nama acak: bukan nama file dari pengguna
    cv2.imwrite(os.path.join(UPLOAD, nama), img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return nama


@router.post('')
async def kirim(jenis: str = Form(...), catatan: str = Form(''), lokasi: str = Form(''),
                lat: float | None = Form(None), lng: float | None = Form(None),
                foto: UploadFile | None = File(None), user=Depends(current_user)):
    if jenis not in JENIS:
        raise HTTPException(422, 'Jenis kejadian tidak dikenal')
    if len(catatan) > 500 or len(lokasi) > 200:
        raise HTTPException(422, 'Catatan maksimal 500 karakter')
    if (lat is None) != (lng is None) or (lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180)):
        raise HTTPException(422, 'Koordinat tidak valid')
    n = db.execute('select count(*) from reports where user_id=? and ts>?', (user['id'], time.time() - 3600)).fetchone()[0]
    if n >= MAX_PER_JAM:
        raise HTTPException(429, 'Terlalu banyak laporan dalam 1 jam terakhir')
    nama = None
    if foto is not None and foto.filename:
        data = await foto.read(MAX_FOTO + 1)
        if len(data) > MAX_FOTO:
            raise HTTPException(413, 'Foto maksimal 5 MB')
        nama = simpan_foto(data)
    db.execute('insert into reports(user_id,ts,jenis,lokasi,catatan,lat,lng,foto) values(?,?,?,?,?,?,?,?)',
               (user['id'], time.time(), jenis, lokasi.strip(), catatan.strip(), lat, lng, nama))
    db.commit()
    return {'ok': True}


@router.get('/mine')
def laporan_saya(user=Depends(current_user)):
    rows = db.execute('select id, ts, jenis, lokasi, catatan, status, foto is not null from reports '
                      'where user_id=? order by ts desc limit 20', (user['id'],)).fetchall()
    return [dict(zip(['id', 'ts', 'jenis', 'lokasi', 'catatan', 'status', 'ada_foto'], r)) for r in rows]


@router.get('/aktif', dependencies=[Depends(current_user)])
def aktif(jam: float = 3):
    """Ringkasan untuk notifikasi peta: laporan terbaru dikelompokkan per jenis & sel ±110 m.
    Tidak menyertakan identitas pelapor maupun isi catatan."""
    rows = db.execute("select jenis, lat, lng, ts from reports where ts>? and status!='ditolak' and lat is not null",
                      (time.time() - min(jam, 24) * 3600,)).fetchall()
    grup = {}
    for jenis, lat, lng, ts in rows:
        g = grup.setdefault((jenis, round(lat, 3), round(lng, 3)),
                            {'jenis': jenis, 'lat': lat, 'lng': lng, 'jumlah': 0, 'terakhir': ts})
        g['jumlah'] += 1
        g['terakhir'] = max(g['terakhir'], ts)
    return sorted(grup.values(), key=lambda g: -g['jumlah'])


@router.get('/{rid}/foto')
def foto_laporan(rid: int, user=Depends(current_user)):
    """Foto bisa memuat wajah/plat nomor, jadi hanya pelapor yang boleh melihat (operator: tambahkan nanti)."""
    row = db.execute('select foto from reports where id=? and user_id=?', (rid, user['id'])).fetchone()
    if not row or not row[0]:
        raise HTTPException(404, 'Tidak ditemukan')
    return FileResponse(os.path.join(UPLOAD, row[0]), media_type='image/jpeg')

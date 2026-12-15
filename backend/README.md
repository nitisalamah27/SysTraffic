# Backend SysTraffic
1. Taruh `best_yolov9_traffic_v2.pt` di folder ini dan video CCTV `.mp4` di `video/` (atau `SOURCE=rtsp://...`).
2. `pip install -r requirements.txt`
3. `uvicorn app:app --port 8000` (video & model berjalan otomatis; `BOBOT`/`SOURCE` opsional)

Cek: /api/video (stream MJPEG berisi bounding box, perlu login), /ws/live (metrik per frame), /api/health (termasuk kualitas tracking), /api/stats?min_durasi=5, /api/conflicts, /api/snapshot.jpg
`ssm_core.py` = kalibrasi/TTC/PET dari notebook versi terbaru. Bila parameter di notebook berubah, samakan bagian header file ini.

## Autentikasi
Set sebelum menjalankan di produksi: `JWT_SECRET`, `NIK_PEPPER` (acak, panjang, simpan rahasia), `COOKIE_SECURE=1` (HTTPS).
Endpoint: POST /api/auth/register | login | logout, GET /api/auth/me. Data live, statistik, dan laporan butuh login.

## Laporan
POST /api/reports (multipart: jenis, catatan, lokasi, lat, lng, foto), GET /api/reports/mine, /aktif, /{id}/foto.
Foto disimpan di `UPLOAD_DIR` (default `uploads/`), di-encode ulang tanpa EXIF. Cadangkan folder ini bersama database.

## Melihat database
`python lihat_data.py` (dari folder backend) menampilkan pengguna & laporan. Atau buka `systraffic.db` dengan DB Browser for SQLite / ekstensi VS Code "SQLite Viewer". Foto laporan ada di folder `uploads/`.

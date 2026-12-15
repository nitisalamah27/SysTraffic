# Deploy SysTraffic ke Railway (satu service full-stack)

1. Upload isi folder ini ke root repository GitHub (jangan ikutkan model `.pt`, video, `.env`, database lokal, atau folder virtual environment).
2. Buat project Railway, tambahkan service dari repository GitHub tersebut. Railway akan mendeteksi `Dockerfile` di root.
3. Tambahkan Railway Volume ke service dengan mount path `/data`.
4. Tambahkan Variables berikut di service:
   - `JWT_SECRET` = string acak panjang dan rahasia
   - `NIK_PEPPER` = string acak lain, rahasia, dan jangan diganti setelah ada akun
   - `COOKIE_SECURE` = `1`
   - `DB` = `/data/systraffic.db`
   - `UPLOAD_DIR` = `/data/uploads`
   - `BOBOT` = `/data/best_yolov9_traffic_v2.pt`
   - `SOURCE` = `/data/video.mp4`
   - `LOOP` = `1` (opsional)
5. Deploy. Setelah deployment berjalan, buat Public Domain di Settings > Networking.
6. Upload file model dan video ke volume `/data` menggunakan Railway CLI `railway volume files upload <file-lokal> /best_yolov9_traffic_v2.pt` dan `railway volume files upload <video-lokal> /video.mp4`. Pastikan CLI sudah login dan terhubung ke project/service yang benar.
7. Redeploy/restart service setelah aset tersedia, lalu cek `/api/health` dan `/docs`.

## Penting
- File ZIP sumber yang diberikan tidak berisi file model YOLO `.pt` maupun video `.mp4`; keduanya harus disediakan terpisah.
- Railway Free saat ini memiliki batas 0.5 GB RAM per service, 0.5 GB volume, dan $1 kredit penggunaan bulanan. YOLO + PyTorch + OpenCV video processing kemungkinan tidak cocok untuk inference stabil pada batas ini. Uji dahulu dan pantau Metrics/Logs; jangan menganggap deteksi video akan berjalan hanya karena website/API berhasil online.
- SQLite dan foto laporan diarahkan ke volume agar tidak hilang saat container diganti. Backup volume/database tetap diperlukan.
- `JWT_SECRET` dan `NIK_PEPPER` wajib diisi sebelum menerima pengguna. Jangan kirim nilainya ke siapa pun atau commit ke GitHub.

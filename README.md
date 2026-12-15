# SysTraffic: panduan menjalankan

## Yang dipasang di komputer (sekali saja)
1. **Node.js LTS** (v18 ke atas) dari https://nodejs.org   -> untuk frontend. Cek: `node -v`
2. **Python 3.10 ke atas** dari https://python.org          -> untuk backend. Cek: `python --version`
   Windows: centang "Add Python to PATH" saat instal.
Tidak perlu instal database (SQLite sudah bawaan Python), Git, atau ffmpeg.

## Siapkan model dan video (di belakang, bukan lewat web)
- Salin `best_yolov9_traffic_v2.pt` ke folder `backend/`.
- Taruh video rekaman CCTV (`.mp4`) di folder `backend/video/`. Backend otomatis memakai video pertama di situ.
  (Atau set `SOURCE=path/video.mp4` / `SOURCE=rtsp://...`.)

## Terminal 1: backend
    cd backend
    python -m venv .venv
    .venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Mac/Linux)
    pip install -r requirements.txt
    set JWT_SECRET=isi-acak-panjang & set NIK_PEPPER=isi-acak-lain          (Windows CMD)
    export JWT_SECRET=... NIK_PEPPER=...                                     (Mac/Linux)
    uvicorn app:app --port 8000
(Bobot/video bernama lain: tambahkan BOBOT=... dan SOURCE=... sebelum uvicorn.)
Opsional: `MAX_FRAMES=1000` (analisis 1.000 frame pertama, sama seperti notebook), `LOOP=0` (putar sekali saja), `LEBAR_STREAM=640` (lebih ringan di CPU/jaringan).

## Terminal 2: frontend
    npm install
    npm run dev
Buka http://localhost:5173 , daftar akun, lalu login.

## Catatan
- `pip install` pertama kali besar (PyTorch ~ratusan MB sampai 2 GB), butuh waktu.
- Bila `lap` gagal terpasang di Windows: `pip install lapx`.
- GPU NVIDIA opsional; tanpa GPU tetap jalan tapi lambat (CPU).
- Dashboard menampilkan status (MEMUAT MODEL → LIVE · MODEL). Video mulai terputar otomatis begitu model selesai dimuat; tidak ada data simulasi lagi.

## Tampilan
Tema terang saja, responsif: sidebar di desktop, tab bawah + header di HP. Halaman Pantauan memutar video CCTV berisi bounding box dari model, dengan KPI risiko (near-miss, waspada, TTC terendah, U-turn) dan daftar objek yang bisa diketuk untuk detail.

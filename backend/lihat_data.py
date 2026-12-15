"""Lihat isi database tanpa mengubahnya.   python lihat_data.py   (jalankan dari folder backend)
Kolom rahasia (hash password, hash NIK) sengaja tidak ditampilkan."""
import os, sqlite3, sys
from datetime import datetime

path = os.getenv('DB', 'systraffic.db')
if not os.path.exists(path):
    sys.exit(f'Database tidak ditemukan: {os.path.abspath(path)}\nJalankan dari folder backend, atau set DB=path/ke/file.db')
db = sqlite3.connect(f'file:{path}?mode=ro', uri=True)          # mode baca saja
wkt = lambda t: datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M') if t else '-'

print(f'Database: {os.path.abspath(path)}\n')
print('=== PENGGUNA ===')
print(f"{'ID':<4}{'NIK':<22}{'Terdaftar':<18}{'Laporan':<8}")
for i, last4, created, n in db.execute('select u.id, u.nik_last4, u.created, (select count(*) from reports r where r.user_id=u.id) from users u order by u.id'):
    print(f'{i:<4}{"•••• •••• •••• " + last4:<22}{wkt(created):<18}{n:<8}')

print('\n=== LAPORAN (terbaru dulu) ===')
print(f"{'ID':<4}{'User':<5}{'Waktu':<18}{'Jenis':<17}{'Status':<14}{'Foto':<5}{'Koordinat':<22}Catatan")
for i, uid, ts, jenis, status, foto, lat, lng, cat in db.execute(
        'select id, user_id, ts, jenis, status, foto, lat, lng, catatan from reports order by ts desc limit 50'):
    koor = f'{lat:.5f}, {lng:.5f}' if lat is not None else '-'
    print(f'{i:<4}{uid:<5}{wkt(ts):<18}{jenis:<17}{status:<14}{"ya" if foto else "-":<5}{koor:<22}{(cat or "")[:40]}')

"""Database. SQLite untuk pengembangan; untuk produksi pindah ke PostgreSQL (skema sama)."""
import os, sqlite3
db = sqlite3.connect(os.getenv('DB', 'systraffic.db'), check_same_thread=False)
db.executescript('''
create table if not exists users(
  id integer primary key,
  nik_hash text unique not null,      -- HMAC(NIK): untuk cari/unik, NIK asli TIDAK disimpan
  nik_last4 text not null,            -- hanya untuk tampilan profil (•••• 4821)
  pw_hash text not null,              -- Argon2id
  created real not null
);
create table if not exists reports(
  id integer primary key, user_id integer references users(id),
  ts real, jenis text, lokasi text, catatan text,
  lat real, lng real, foto text,
  status text not null default 'baru'    -- baru | terverifikasi | ditolak (moderasi oleh operator)
);
create index if not exists idx_reports_ts on reports(ts);
''')
# migrasi untuk database lama yang dibuat sebelum kolom ini ada
ada = {r[1] for r in db.execute('pragma table_info(reports)')}
for kol, tipe in [('lat', 'real'), ('lng', 'real'), ('foto', 'text'), ("status", "text not null default 'baru'")]:
    if kol.split()[0] not in ada:
        db.execute(f'alter table reports add column {kol} {tipe}')
db.commit()

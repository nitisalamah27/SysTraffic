"""Autentikasi: NIK + password -> JWT di cookie httpOnly."""
import hashlib, hmac, os, re, secrets, time
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel
from db import db

# WAJIB diisi lewat environment di produksi. Tanpa JWT_SECRET, semua sesi hangus tiap server restart.
SECRET = os.getenv('JWT_SECRET') or secrets.token_urlsafe(32)
# Jangan ganti PEPPER setelah ada pengguna: akun lama tidak akan bisa login.
PEPPER = (os.getenv('NIK_PEPPER') or 'ganti-di-produksi').encode()
COOKIE, TTL = 'st_token', 24 * 3600
SECURE = os.getenv('COOKIE_SECURE') == '1'          # set 1 bila memakai HTTPS

ph = PasswordHasher()
DUMMY = ph.hash('dummy')                            # samakan waktu respons saat NIK tak ada
router = APIRouter(prefix='/api/auth')
gagal: dict[str, list[float]] = {}                  # rate limit sederhana (ganti Redis bila multi-server)


class Kredensial(BaseModel):
    nik: str
    password: str


def hash_nik(nik: str) -> str:
    return hmac.new(PEPPER, nik.encode(), hashlib.sha256).hexdigest()


def _cek_input(k: Kredensial):
    if not re.fullmatch(r'\d{16}', k.nik):
        raise HTTPException(422, 'NIK harus 16 digit angka')
    if len(k.password) < 8:
        raise HTTPException(422, 'Password minimal 8 karakter')


def _set_cookie(resp: Response, uid: int):
    token = jwt.encode({'sub': str(uid), 'exp': int(time.time()) + TTL}, SECRET, algorithm='HS256')
    resp.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite='lax', secure=SECURE, path='/')


def user_id_dari_token(token: str | None) -> int | None:
    try:
        return int(jwt.decode(token, SECRET, algorithms=['HS256'])['sub'])
    except Exception:
        return None


def current_user(st_token: str | None = Cookie(default=None)) -> dict:
    uid = user_id_dari_token(st_token)
    row = db.execute('select id, nik_last4, created from users where id=?', (uid,)).fetchone() if uid else None
    if not row:
        raise HTTPException(401, 'Belum login')
    return {'id': row[0], 'nik_last4': row[1], 'created': row[2]}


def _publik(u: dict) -> dict:
    n = db.execute('select count(*) from reports where user_id=?', (u['id'],)).fetchone()[0]
    return {'nik_last4': u['nik_last4'], 'laporan': n}


@router.post('/register')
def register(k: Kredensial, resp: Response):
    _cek_input(k)
    try:
        cur = db.execute('insert into users(nik_hash,nik_last4,pw_hash,created) values(?,?,?,?)',
                         (hash_nik(k.nik), k.nik[-4:], ph.hash(k.password), time.time()))
        db.commit()
    except Exception:
        raise HTTPException(409, 'NIK sudah terdaftar')
    _set_cookie(resp, cur.lastrowid)
    return _publik({'id': cur.lastrowid, 'nik_last4': k.nik[-4:]})


@router.post('/login')
def login(k: Kredensial, request: Request, resp: Response):
    _cek_input(k)
    kunci = f"{request.client.host}:{hash_nik(k.nik)}"
    now = time.time()
    gagal[kunci] = [t for t in gagal.get(kunci, []) if now - t < 900]
    if len(gagal[kunci]) >= 5:
        raise HTTPException(429, 'Terlalu banyak percobaan, coba lagi 15 menit lagi')
    row = db.execute('select id, nik_last4, pw_hash from users where nik_hash=?', (hash_nik(k.nik),)).fetchone()
    try:
        ph.verify(row[2] if row else DUMMY, k.password)
        ok = row is not None
    except VerifyMismatchError:
        ok = False
    if not ok:
        gagal[kunci].append(now)
        raise HTTPException(401, 'NIK atau password salah')
    gagal.pop(kunci, None)
    _set_cookie(resp, row[0])
    return _publik({'id': row[0], 'nik_last4': row[1]})


@router.post('/logout')
def logout(resp: Response):
    resp.delete_cookie(COOKIE, path='/')
    return {'ok': True}


@router.get('/me')
def me(request: Request):
    return _publik(current_user(request.cookies.get(COOKIE)))

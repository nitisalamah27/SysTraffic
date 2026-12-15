"""API SysTraffic.  Jalankan:  uvicorn app:app --host 0.0.0.0 --port 8000"""
import asyncio, os, time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect, Response
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from engine import engine
from db import db
from reports import router as reports_router
from auth import router as auth_router, current_user, user_id_dari_token, COOKIE
from ssm_core import TTC_KRITIS



@asynccontextmanager
async def lifespan(_):
    engine.start()
    yield

app = FastAPI(title='SysTraffic API', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('CORS', '*').split(','), allow_methods=['*'], allow_headers=['*'], allow_credentials=os.getenv('CORS', '*') != '*')
app.include_router(auth_router)
app.include_router(reports_router)


@app.get('/api/health')
def health():
    return {'ok': True, 'status': engine.status, 'pesan': engine.pesan, 'video': engine.source,
            'frame': engine.snapshot['frame'], 'tracking': engine.diag}


@app.websocket('/ws/live')
async def ws_live(ws: WebSocket):
    if user_id_dari_token(ws.cookies.get(COOKIE)) is None:
        await ws.close(code=4401)               # data live hanya untuk pengguna login
        return
    await ws.accept()
    try:
        while True:                                   # ~10 pembaruan/detik
            with engine.lock:
                snap = engine.snapshot
            await ws.send_json(snap)
            await asyncio.sleep(0.1)
    except WebSocketDisconnect:
        pass


@app.get('/api/conflicts', dependencies=[Depends(current_user)])
def conflicts(tingkat: str | None = None, limit: int = 100, min_durasi: int = 0):
    df = engine.df_ttc
    if df is None: return []
    df = df[df.durasi_frame >= min_durasi]      # saring konflik singkat (sering noise tracking)
    if tingkat: df = df[df.tingkat == tingkat.upper()]
    return df.head(limit).to_dict('records')


@app.get('/api/stats', dependencies=[Depends(current_user)])
def stats(min_durasi: int = 0):
    df = engine.df_ttc
    if df is not None: df = df[df.durasi_frame >= min_durasi]
    if df is None or df.empty:
        return {'total': 0, 'near_miss': 0, 'waspada': 0, 'ttc_min': None, 'dominan': '-', 'hist': [0] * 8, 'pasangan': {}}
    nm = df[df.tingkat == 'NEAR_MISS']
    kelas = (df.kelas_a.tolist() + df.kelas_b.tolist())
    bins = [0] * 8
    mx = max(df.waktu_s.max(), 1)
    for w in df.waktu_s: bins[min(7, int(w / mx * 8))] += 1      # distribusi konflik sepanjang rekaman
    return {'total': len(df), 'near_miss': len(nm), 'waspada': len(df) - len(nm),
            'ttc_min': float(df.ttc_min_s.min()), 'dominan': max(set(kelas), key=kelas.count),
            'hist': bins,
            'pasangan': (nm.kelas_a + ' – ' + nm.kelas_b).value_counts().to_dict()}


@app.get('/api/video', dependencies=[Depends(current_user)])
async def video():
    """Stream MJPEG: video CCTV + bounding box hasil model, diputar otomatis (tanpa unggah dari web)."""
    async def gen():
        terakhir = -1
        while True:
            buf = engine.jpg
            if buf is not None and engine.jpg_id != terakhir:
                terakhir = engine.jpg_id
                yield (b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ' + str(len(buf)).encode()
                       + b'\r\n\r\n' + buf + b'\r\n')
            await asyncio.sleep(0.02)
    return StreamingResponse(gen(), media_type='multipart/x-mixed-replace; boundary=frame',
                             headers={'Cache-Control': 'no-store'})


@app.get('/api/snapshot.jpg', dependencies=[Depends(current_user)])
def snapshot_jpg():
    return Response(engine.jpg or b'', media_type='image/jpeg', headers={'Cache-Control': 'no-store'})


# Sajikan frontend hasil build Vite pada domain yang sama dengan API.
FRONTEND_DIR = os.getenv('FRONTEND_DIR', os.path.join(os.path.dirname(__file__), 'static'))
if os.path.isdir(FRONTEND_DIR):
    app.mount('/', StaticFiles(directory=FRONTEND_DIR, html=True), name='frontend')

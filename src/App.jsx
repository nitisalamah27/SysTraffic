import { useEffect, useState } from 'react'
import Peta from './Peta.jsx'

const VIEWS = ['peta', 'statistik', 'lapor', 'profil']
const NAMA = { peta: 'Pantauan', statistik: 'Statistik', lapor: 'Lapor', profil: 'Profil' }
const getView = () => {
  const h = location.hash.slice(1) || 'masuk'
  return h === 'masuk' || VIEWS.includes(h) ? h : 'peta'
}
const go = (h) => { location.hash = h }

const PATH = {
  peta: 'M23 7l-7 5 7 5V7zM3 5h11a2 2 0 012 2v10a2 2 0 01-2 2H3a2 2 0 01-2-2V7a2 2 0 012-2z',
  statistik: 'M4 20V10m6 10V4m6 16v-7m4 7H2',
  lapor: 'M12 9v4m0 4h.01M10.3 3.9L2.4 18a2 2 0 001.7 3h15.8a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z',
  profil: 'M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2M12 11a4 4 0 100-8 4 4 0 000 8z',
}
const Icon = ({ n }) => (
  <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATH[n]} /></svg>
)

function Login({ onOk }) {
  const [mode, setMode] = useState('login')
  const [nik, setNik] = useState('')
  const [pw, setPw] = useState('')
  const [show, setShow] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const valid = nik.length === 16 && pw.length >= 8

  const submit = async (e) => {
    e.preventDefault(); if (!valid) return
    setErr(''); setBusy(true)
    try {
      const r = await fetch('/api/auth/' + mode, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ nik, password: pw }) })
      const d = await r.json().catch(() => ({}))
      if (r.ok) onOk(d)
      else setErr(typeof d.detail === 'string' ? d.detail : 'Data tidak valid')
    } catch { setErr('Server tidak terjangkau') } finally { setBusy(false) }
  }

  return (
    <section id="masuk">
      <div className="l">
        <h2>Lihat risiko jalan sebelum Anda lewat.</h2>
        <p>Pantauan near-miss, kepadatan, dan laporan kejadian dari pengguna di sekitar Anda.</p>
      </div>
      <div className="r">
        <form onSubmit={submit}>
          <div className="logo" style={{ paddingLeft: 0 }}><i />SysTraffic</div>
          <h1 style={{ fontSize: 20, marginBottom: 4 }}>{mode === 'login' ? 'Masuk ke akun' : 'Buat akun baru'}</h1>
          <label htmlFor="nik">NIK</label>
          <input id="nik" inputMode="numeric" maxLength={16} autoComplete="username" placeholder="16 digit NIK" value={nik} onChange={(e) => setNik(e.target.value.replace(/\D/g, ''))} />
          <p className="hint"><span>{nik.length === 16 ? '✓ Format sesuai' : 'Hanya angka'}</span><span>{nik.length}/16</span></p>
          <label htmlFor="pw">Password</label>
          <div className="pwrap">
            <input id="pw" type={show ? 'text' : 'password'} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} placeholder={mode === 'login' ? 'Password' : 'Minimal 8 karakter'} value={pw} onChange={(e) => setPw(e.target.value)} />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Sembunyikan password' : 'Tampilkan password'}>{show ? 'Sembunyi' : 'Lihat'}</button>
          </div>
          {mode === 'register' && <p className="hint"><span>{pw.length >= 8 ? '✓ Panjang cukup' : 'Minimal 8 karakter'}</span></p>}
          {err && <p className="err" role="alert">{err}</p>}
          <p style={{ height: 10 }} />
          <button className="btn full" type="submit" disabled={busy || !valid}>{busy ? 'Memproses…' : mode === 'login' ? 'Login' : 'Daftar'}</button>
          <p style={{ textAlign: 'center', marginTop: 16 }}>
            <button type="button" className="lnk" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setErr('') }}>
              {mode === 'login' ? 'Belum punya akun? Daftar' : 'Sudah punya akun? Login'}
            </button>
          </p>
        </form>
      </div>
    </section>
  )
}

function Statistik() {
  const [st, setSt] = useState(null)
  const [sel, setSel] = useState(null)
  useEffect(() => { fetch('/api/stats').then((r) => (r.ok ? r.json() : null)).then(setSt).catch(() => {}) }, [])
  const real = !!(st && st.total > 0 && st.hist?.some((v) => v))
  const vals = real ? st.hist : [3, 5, 6, 10, 6, 5, 9, 4]
  const mx = Math.max(...vals)
  const lab = (i) => (real ? 'S' + (i + 1) : String(6 + i * 2).padStart(2, '0'))
  return (
    <>
      <div className="head">
        <div><h1>Statistik</h1><p className="sub">{real ? 'Ringkasan dari hasil analisis model' : 'Contoh data tampilan'}</p></div>
        <select aria-label="Wilayah"><option>Jatijajar</option><option>Margonda</option><option>Cinere</option></select>
      </div>
      <div className="grid2">
        <div className="panel">
          <h2>{real ? 'Konflik sepanjang rekaman' : 'Jam paling rawan'}</h2>
          <div className="hist">
            {vals.map((v, i) => (
              <button key={i} className={'hb' + (v === mx ? ' hot' : '') + (sel === i ? ' sel' : '')} onClick={() => setSel(sel === i ? null : i)} aria-label={`${lab(i)}: ${v}`}>
                <div className="col"><b style={{ flexGrow: 100 - (v / mx) * 100, flexBasis: 0 }} /><span>{v}</span><i style={{ flexGrow: (v / mx) * 100, flexBasis: 0 }} /></div>
                <em>{lab(i)}</em>
              </button>
            ))}
          </div>
          <div className="detailbar">{sel == null ? 'Ketuk salah satu batang untuk melihat detail.' : `${real ? 'Segmen ' + (sel + 1) : 'Jam ' + lab(sel) + ':00'} · ${vals[sel]} konflik (${Math.round((vals[sel] / vals.reduce((a, b) => a + b, 0)) * 100)}% dari total)`}</div>
        </div>
        <div className="panel">
          <h2>{real ? 'Ringkasan analisis' : 'Ringkasan 7 hari'}</h2>
          <div className="row"><span>Total near-miss</span><b>{real ? st.near_miss : 142}</b></div>
          <div className="row"><span>TTC terendah</span><b>{real && st.ttc_min != null ? st.ttc_min.toFixed(2).replace('.', ',') + ' dtk' : '1,4 dtk'}</b></div>
          <div className="row"><span>Objek dominan</span><b>{real ? st.dominan : 'Motor'}</b></div>
        </div>
      </div>
    </>
  )
}

const STATUS = { baru: 'Menunggu verifikasi', terverifikasi: 'Terverifikasi', ditolak: 'Ditolak' }

function Lapor({ onSent }) {
  const jenis = ['Kecelakaan', 'Hampir tabrakan', 'Jalan rusak', 'Lainnya']
  const [pilih, setPilih] = useState(jenis[0])
  const [cat, setCat] = useState('')
  const [foto, setFoto] = useState(null)
  const [prev, setPrev] = useState('')
  const [pos, setPos] = useState(null)
  const [lokasi, setLokasi] = useState('Mencari lokasi…')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [riwayat, setRiwayat] = useState([])

  const muat = () => fetch('/api/reports/mine').then((r) => (r.ok ? r.json() : [])).then(setRiwayat).catch(() => {})

  useEffect(() => {
    muat()
    if (!navigator.geolocation) { setLokasi('Jl. Jatijajar (lokasi tidak tersedia)'); return }
    navigator.geolocation.getCurrentPosition(
      (p) => { const q = { lat: p.coords.latitude, lng: p.coords.longitude }; setPos(q); setLokasi(`${q.lat.toFixed(5)}, ${q.lng.toFixed(5)}`) },
      () => setLokasi('Jl. Jatijajar (lokasi tidak diizinkan)'),
      { timeout: 8000 },
    )
  }, [])

  useEffect(() => {
    if (!foto) { setPrev(''); return }
    const u = URL.createObjectURL(foto); setPrev(u)
    return () => URL.revokeObjectURL(u)
  }, [foto])

  const pilihFoto = (e) => {
    const f = e.target.files[0] || null
    if (f && f.size > 5 * 1024 * 1024) { setErr('Foto maksimal 5 MB'); e.target.value = ''; return }
    setErr(''); setFoto(f)
  }

  const kirim = async (e) => {
    e.preventDefault(); setErr(''); setBusy(true)
    const fd = new FormData()
    fd.append('jenis', pilih); fd.append('catatan', cat); fd.append('lokasi', lokasi)
    if (pos) { fd.append('lat', pos.lat); fd.append('lng', pos.lng) }
    if (foto) fd.append('foto', foto)
    const form = e.target
    try {
      const r = await fetch('/api/reports', { method: 'POST', body: fd })
      if (r.ok) { setCat(''); setFoto(null); setPilih(jenis[0]); form.reset(); muat(); onSent() }
      else { const d = await r.json().catch(() => ({})); setErr(typeof d.detail === 'string' ? d.detail : 'Gagal mengirim laporan') }
    } catch { setErr('Server tidak terjangkau') } finally { setBusy(false) }
  }

  return (
    <>
      <div className="head"><div><h1>Lapor Kejadian</h1><p className="sub">Bantu pengguna lain di sekitar Anda</p></div></div>
      <form className="form panel" onSubmit={kirim}>
        <label style={{ marginTop: 0 }}>Jenis kejadian</label>
        <div className="chips">
          {jenis.map((j) => <button type="button" key={j} className={'chip' + (pilih === j ? ' on' : '')} aria-pressed={pilih === j} onClick={() => setPilih(j)}>{j}</button>)}
        </div>
        <label htmlFor="lok">Lokasi otomatis</label>
        <input id="lok" value={lokasi} readOnly />
        <label htmlFor="foto">Tambah foto (opsional)</label>
        <input id="foto" type="file" accept="image/*" onChange={pilihFoto} />
        {prev && <div className="thumb"><img src={prev} alt="Pratinjau foto" /><button type="button" aria-label="Hapus foto" onClick={() => { setFoto(null); document.getElementById('foto').value = '' }}>×</button></div>}
        <label htmlFor="cat">Catatan singkat</label>
        <textarea id="cat" rows="4" maxLength={500} placeholder="Apa yang terjadi?" value={cat} onChange={(e) => setCat(e.target.value)} />
        <p className="hint"><span /><span>{cat.length}/500</span></p>
        {err && <p className="err" role="alert">{err}</p>}
        <p style={{ height: 8 }} />
        <button className="btn full" type="submit" disabled={busy}>{busy ? 'Mengirim…' : 'Kirim Laporan'}</button>
      </form>

      {riwayat.length > 0 && (
        <div className="panel form" style={{ marginTop: 16 }}>
          <h2>Laporan saya</h2>
          {riwayat.map((r) => (
            <div className="row" key={r.id}>
              <span>{r.jenis}<small className="mute" style={{ display: 'block' }}>{new Date(r.ts * 1000).toLocaleString('id-ID')}{r.ada_foto ? ' · ada foto' : ''}</small></span>
              <span className={'tag ' + (r.status === 'terverifikasi' ? 'g' : r.status === 'ditolak' ? 'r' : '')}>{STATUS[r.status] || r.status}</span>
            </div>
          ))}
        </div>
      )}
    </>
  )
}

function Profil({ user, notif, setNotif, keluar }) {
  const [u, setU] = useState(user)
  useEffect(() => { fetch('/api/auth/me').then((r) => r.ok && r.json()).then((d) => d && setU(d)).catch(() => {}) }, [])
  return (
    <>
      <div className="head"><div><h1>Profil</h1></div></div>
      <div className="panel" style={{ maxWidth: 520 }}>
        <div className="risk" style={{ marginBottom: 6 }}>
          <div className="avatar">{u.nik_last4}</div>
          <div><b style={{ fontSize: 16 }}>Pengguna SysTraffic</b><small className="mute" style={{ display: 'block' }}>NIK •••• •••• •••• {u.nik_last4}</small></div>
        </div>
        <div className="row"><span>Laporan terkirim</span><b>{u.laporan}</b></div>
        <div className="row">
          <span>Notifikasi peringatan<small className="mute" style={{ display: 'block' }}>Banner risiko di halaman Pantauan</small></span>
          <button className={'sw' + (notif ? ' on' : '')} role="switch" aria-checked={notif} aria-label="Notifikasi peringatan" onClick={() => setNotif(!notif)} />
        </div>
        <p style={{ height: 8 }} />
        <button className="btn ghost full" onClick={keluar}>Keluar</button>
      </div>
    </>
  )
}

export default function App() {
  const [view, setView] = useState(getView)
  const [user, setUser] = useState(undefined) // undefined = memeriksa sesi, null = belum login
  const [toast, setToast] = useState('')
  const [notif, setNotifState] = useState(() => { try { return localStorage.getItem('st_notif') !== '0' } catch { return true } })
  const setNotif = (v) => { setNotifState(v); try { localStorage.setItem('st_notif', v ? '1' : '0') } catch { /* abaikan */ } }

  useEffect(() => {
    fetch('/api/auth/me').then((r) => (r.ok ? r.json() : null)).then(setUser).catch(() => setUser(null))
  }, [])
  useEffect(() => {
    const on = () => { setView(getView()); window.scrollTo(0, 0) }
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(''), 2200)
    return () => clearTimeout(t)
  }, [toast])
  useEffect(() => { if (user && view === 'masuk') go('peta') }, [user, view])

  if (user === undefined) return null
  if (!user) return <Login onOk={(u) => { setUser(u); go('peta') }} />
  if (view === 'masuk') return null

  const sent = () => { setToast('Laporan terkirim'); setTimeout(() => go('peta'), 900) }
  const keluar = async () => {
    await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
    setUser(null); go('masuk')
  }

  return (
    <>
      <div className="app">
        <nav aria-label="Navigasi utama">
          <div className="logo"><i />SysTraffic</div>
          {VIEWS.map((v) => <a key={v} href={'#' + v} className={view === v ? 'on' : ''} aria-current={view === v ? 'page' : undefined}><Icon n={v} />{NAMA[v]}</a>)}
          <div className="who">Masuk sebagai •••• {user.nik_last4}<br /><button className="lnk" onClick={keluar}>Keluar</button></div>
        </nav>
        <div>
          <header className="topbar"><div className="logo"><i />SysTraffic</div><span>{NAMA[view]}</span></header>
          <main key={view} className="view">
            {view === 'peta' && <Peta goLapor={() => go('lapor')} notif={notif} />}
            {view === 'statistik' && <Statistik />}
            {view === 'lapor' && <Lapor onSent={sent} />}
            {view === 'profil' && <Profil user={user} notif={notif} setNotif={setNotif} keluar={keluar} />}
          </main>
        </div>
      </div>
      <div className={'toast' + (toast ? ' on' : '')} role="status">{toast}</div>
    </>
  )
}

import { useEffect, useState } from 'react'
import { useLive, levelOf } from './useLive.js'

const GROUP = { mobil: 'mobil', motor: 'motor', bus: 'besar', truk: 'besar', orang: 'rentan', sepeda: 'rentan', gerobak: 'lain' }
const CHIPS = [['mobil', 'Mobil', '#374151'], ['motor', 'Motor', '#16a34a'], ['besar', 'Bus/Truk', '#2563eb'], ['rentan', 'Orang/Sepeda', '#d99a00'], ['lain', 'Gerobak', '#7c8696']]
const LABEL = { r: 'NEAR-MISS', a: 'WASPADA', '': 'AMAN' }
const GERAK = { STRAIGHT: 'Lurus', TURNING: 'Belok', U_TURN: 'U-turn' }
const BADGE = { menghubungkan: 'MENGHUBUNGKAN', memuat: 'MEMUAT MODEL', jalan: 'LIVE · MODEL', selesai: 'SELESAI', error: 'ERROR', tanpa_video: 'TANPA VIDEO', tanpa_bobot: 'TANPA BOBOT' }
const TUNGGU = { menghubungkan: 'Menghubungkan ke server…', memuat: 'Model sedang dimuat, video akan diputar otomatis.' }
// warna legenda = warna bounding box di video (lihat WARNA di backend/engine.py)
const LEGENDA = [['#4caf50', 'Lurus'], ['#ffc800', 'Belok'], ['#aa3cc8', 'U-turn'], ['#e5393b', 'Konflik (TTC ≤ 3 dtk)'], ['#aaaaaa', 'Di luar area ukur']]

function Video({ aktif, pesan }) {
  const [n, setN] = useState(0)
  if (!aktif) return <div className="vid ph">{pesan}</div>
  return <img className="vid" src={`/api/video?c=${n}`} alt="Rekaman CCTV dengan bounding box hasil model"
    onError={() => setTimeout(() => setN((x) => x + 1), 2000)} />
}

export default function Peta({ goLapor, notif = true }) {
  const live = useLive()
  const { status, objs, near, warn, skor, ttc_min, rekap, frame, total_frame, waktu_s, video } = live
  const siap = status === 'jalan' || status === 'selesai'

  const [selId, setSelId] = useState(null)
  const [off, setOff] = useState({})
  const [onlyConf, setOnlyConf] = useState(false)
  const [q, setQ] = useState('')
  const [gone, setGone] = useState({})
  const [lap, setLap] = useState([])

  useEffect(() => {
    const f = () => fetch('/api/reports/aktif').then((r) => (r.ok ? r.json() : [])).then(setLap).catch(() => {})
    f()
    const t = setInterval(f, 30000)
    return () => clearInterval(t)
  }, [])
  // alert yang sudah ditutup muncul lagi bila kondisinya hilang lalu terjadi lagi
  useEffect(() => { if (!near) setGone((g) => (g.near ? { ...g, near: false } : g)) }, [near])
  useEffect(() => { if (!warn) setGone((g) => (g.warn ? { ...g, warn: false } : g)) }, [warn])

  const o = selId == null ? null : objs.find((x) => x.id === selId) || null
  const objScore = o ? (o.ttc ? Math.round(Math.min(100, ((3 - o.ttc) / 3) * 100)) : Math.round(Math.min(100, 10 + (o.kmh / 14) * 8))) : 0

  const color = near ? 'var(--red)' : warn ? 'var(--amber)' : 'var(--green)'
  const label = near ? 'Risiko Tinggi' : warn ? 'Waspada' : 'Aman'
  const density = objs.length >= 8 ? 'Padat' : objs.length >= 5 ? 'Sedang' : 'Lancar'
  const vulnerable = [...new Set(objs.filter((x) => ['motor', 'orang', 'sepeda'].includes(x.k)).map((x) => x.k))].join(', ')
  const ql = q.trim().toLowerCase()
  const list = objs.filter((ob) => !off[GROUP[ob.k] || 'lain'] && (!onlyConf || ob.ttc != null) && (!ql || String(ob.id).includes(ql) || ob.k.includes(ql)))
  const pct = total_frame > 0 ? Math.min(100, (frame / total_frame) * 100) : null
  const sub = siap ? `${video || 'rekaman CCTV'} · diproses model` : 'menunggu model'

  return (
    <>
      <div className="head">
        <div><h1>Pantauan CCTV</h1><p className="sub">U-turn Jatijajar · {sub}</p></div>
      </div>

      {notif && (
        <div className="alerts">
          {near > 0 && !gone.near && <div className="al r"><b>Zona berisiko tinggi 300 m di depan</b>U-turn Jatijajar: {near} objek near-miss. Kurangi kecepatan.<button aria-label="Tutup" onClick={() => setGone({ ...gone, near: true })}>×</button></div>}
          {warn > 0 && !gone.warn && <div className="al y"><b>Konflik waspada terdeteksi</b>{warn} objek dengan TTC ≤ 3 detik di zona U-turn.<button aria-label="Tutup" onClick={() => setGone({ ...gone, warn: true })}>×</button></div>}
          {lap.slice(0, 3).map((g) => { const key = g.jenis + g.lat + g.lng; return !gone[key] && (
            <div className="al y" key={key}><b>Insiden dilaporkan</b>{g.jenis}: {g.jumlah} laporan pengguna dalam 3 jam terakhir<button aria-label="Tutup" onClick={() => setGone({ ...gone, [key]: true })}>×</button></div>) })}
        </div>
      )}

      <div className="kpis">
        <button className={'kpi' + (onlyConf ? ' on' : '')} onClick={() => setOnlyConf(!onlyConf)} aria-pressed={onlyConf}><small>Near-miss</small><b style={{ color: near ? 'var(--red)' : undefined }}>{near}</b></button>
        <button className={'kpi' + (onlyConf ? ' on' : '')} onClick={() => setOnlyConf(!onlyConf)} aria-pressed={onlyConf}><small>Waspada</small><b style={{ color: warn ? 'var(--amberd)' : undefined }}>{warn}</b></button>
        <div className="kpi"><small>Objek aktif</small><b>{objs.length}</b></div>
        <div className="kpi"><small>Kepadatan</small><b>{density}</b></div>
      </div>

      <div className="split">
        <div>
          <div className="map">
            <span className={'live' + (status === 'jalan' ? '' : ' sim')}>{BADGE[status] || status.toUpperCase()}</span>
            <Video aktif={siap} pesan={live.pesan || TUNGGU[status] || 'Menunggu video…'} />
            {pct != null && siap && <div className="prog" aria-hidden="true"><i style={{ width: pct + '%' }} /></div>}
            <button className="fab" aria-label="Lapor kejadian" onClick={goLapor}>!</button>
          </div>
          <div className="legend" aria-label="Arti warna bounding box">
            {LEGENDA.map(([c, t]) => <span key={t}><i style={{ background: c }} />{t}</span>)}
          </div>

          {o && (
            <div className="pick">
              <header><b>{o.k[0].toUpperCase() + o.k.slice(1)} · ID {o.id}</b><span className={'tag ' + (levelOf(o.ttc) || 'g')}>{LABEL[levelOf(o.ttc)]}</span>
                <button aria-label="Tutup detail" onClick={() => setSelId(null)}>×</button></header>
              <dl>
                <div><dt>Kecepatan</dt><dd className="mono">{o.kmh.toFixed(0)} km/j</dd></div>
                <div><dt>Gerak</dt><dd>{GERAK[o.status] || o.status}</dd></div>
                <div><dt>TTC terdekat</dt><dd className="mono">{o.ttc ? o.ttc.toFixed(2) + ' s' : '> 3 s'}</dd></div>
                <div><dt>Skor risiko</dt><dd>{objScore}</dd></div>
              </dl>
            </div>
          )}
          <div className="chips" role="group" aria-label="Filter daftar objek">
            {CHIPS.map(([g, name, c]) => (
              <button key={g} className={'chip' + (off[g] ? ' off' : '')} aria-pressed={!off[g]} onClick={() => setOff({ ...off, [g]: !off[g] })}>
                <i className="dot" style={{ background: c }} />{name}
              </button>
            ))}
            <button className={'chip' + (onlyConf ? ' on' : '')} aria-pressed={onlyConf} onClick={() => setOnlyConf(!onlyConf)}>
              <i className="dot" style={{ background: 'var(--red)' }} />Hanya konflik
            </button>
          </div>
        </div>

        <aside className="panel">
          <h2>U-turn Jatijajar</h2>
          <div className="risk">
            <div className="ring" style={{ '--p': skor, '--c': color }}><span>{skor}</span></div>
            <div><b style={{ color, fontSize: 16 }}>{label}</b><small>{siap ? `Live · detik ke-${waktu_s}` : 'Menunggu model'}</small></div>
          </div>
          <div className="row"><span>TTC terendah saat ini</span><b>{ttc_min != null ? ttc_min.toFixed(2).replace('.', ',') + ' dtk' : '–'}</b></div>
          <div className="row"><span>Near-miss tercatat</span><b>{rekap.near_miss}</b></div>
          <div className="row"><span>Waspada tercatat</span><b>{rekap.waspada}</b></div>
          <div className="row"><span>U-turn terdeteksi</span><b>{rekap.uturn}</b></div>
          <div className="row"><span>Pengguna rentan</span><b>{vulnerable || '–'}</b></div>

          <h2 style={{ marginTop: 16 }}>Daftar objek <span className="mute" style={{ fontWeight: 500 }}>({list.length})</span></h2>
          <input className="search" type="search" aria-label="Cari objek" placeholder="Cari ID atau jenis objek" value={q} onChange={(e) => setQ(e.target.value)} />
          <div className="objs">
            {list.length === 0 && <small className="mute">Tidak ada objek yang cocok.</small>}
            {list.map((ob) => {
              const l = levelOf(ob.ttc)
              return (
                <button key={ob.id} className={`item ${l} ${ob.id === selId ? 'sel' : ''}`} onClick={() => setSelId(ob.id === selId ? null : ob.id)}>
                  <span>ID {ob.id} · {ob.k}</span><span className={`tag ${l || 'g'}`}>{LABEL[l]}</span>
                </button>
              )
            })}
          </div>
          <button className="btn full" style={{ marginTop: 14 }} onClick={goLapor}>Lapor Kejadian</button>
        </aside>
      </div>
    </>
  )
}

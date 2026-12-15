import { useEffect, useState } from 'react'

// Data live dari backend (WebSocket). Video + bounding box datang terpisah lewat /api/video.
const KOSONG = {
  status: 'menghubungkan', pesan: '', frame: -1, total_frame: 0, fps: 0, waktu_s: 0, video: '',
  objs: [], pairs: [], near: 0, warn: 0, skor: 0, ttc_min: null,
  rekap: { near_miss: 0, waspada: 0, uturn: 0, pet: 0 },
}

export const levelOf = (t) => (t == null ? '' : t <= 1.5 ? 'r' : 'a')

export function useLive() {
  const [data, setData] = useState(null)
  useEffect(() => {
    let ws, retry, dead = false
    const open = () => {
      ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/live')
      ws.onmessage = (e) => setData(JSON.parse(e.data))
      ws.onclose = () => { setData(null); if (!dead) retry = setTimeout(open, 2000) }
      ws.onerror = () => ws.close()
    }
    open()
    return () => { dead = true; clearTimeout(retry); ws && ws.close() }
  }, [])
  return data ? { ...KOSONG, ...data } : KOSONG
}

// RAN Foresight 4D — application principale.
// Created By Sabir MGALLES
import { useCallback, useEffect, useMemo, useState } from 'react'
import MapView from './MapView.jsx'
import { Brand, TechCards, Alarms, Inspector, Deck, Login } from './Panels.jsx'
import { api, auth } from './api.js'
import { levelOf } from './risk.js'

export default function App() {
  const [topo, setTopo] = useState(null)
  const [tl, setTl] = useState(null)
  const [overview, setOverview] = useState(null)
  const [alarms, setAlarms] = useState([])
  const [cursor, setCursor] = useState(null)
  const [live, setLive] = useState(true)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [pred, setPred] = useState(null)
  const [layers, setLayers] = useState({ '4G': true, '5G': true, '6G': true })
  const [view3d, setView3d] = useState(true)
  const [orbit, setOrbit] = useState(false)
  const [resetKey, setResetKey] = useState(0)
  const [flyTo, setFlyTo] = useState(null)
  const [user, setUser] = useState(null)
  const [loginOpen, setLoginOpen] = useState(false)
  const [loginErr, setLoginErr] = useState('')
  const [apiErr, setApiErr] = useState('')
  const [satErr, setSatErr] = useState(false)

  const refresh = useCallback(async () => {
    const [t, o, a] = await Promise.all([api.timeline(48), api.overview(), api.alarms()])
    setTl(t); setOverview(o); setAlarms(a)
    return t
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        setTopo(await api.topology())
        const t = await refresh()
        setCursor(t.now)
      } catch (e) { setApiErr('API indisponible — lancez le backend (uvicorn app.main:app --port 8000).') }
    })()
  }, [refresh])

  useEffect(() => {
    if (!auth.token) return
    fetch('/api/auth/me', { headers: { Authorization: `Bearer ${auth.token}` } }).then((r) => (r.ok ? r.json() : Promise.reject())).then(setUser).catch(() => auth.set(null))
  }, [])

  // lecture 4D
  useEffect(() => {
    if (!playing || !tl) return
    const id = setInterval(() => {
      setCursor((c) => {
        if (c >= tl.now) { setPlaying(false); return tl.now }
        return c + 1
      })
    }, 750 / speed)
    return () => clearInterval(id)
  }, [playing, speed, tl])
  useEffect(() => { if (tl && cursor != null) setLive(cursor === tl.now) }, [cursor, tl])

  const idx = useMemo(() => (tl ? Object.fromEntries(tl.cell_ids.map((id, i) => [id, i])) : {}), [tl])
  const stateAt = useMemo(() => {
    if (!tl || cursor == null) return null
    const k = Math.max(0, Math.min(tl.ts.length - 1, cursor - tl.start_t))
    return (id) => {
      const i = idx[id]
      const p = tl.probs[i][k]
      return { probability: p, level: levelOf(p, tl.threshold), down: !!tl.down[i][k] }
    }
  }, [tl, cursor, idx])

  const cards = useMemo(() => {
    if (!tl || !stateAt || !topo) return {}
    const out = {}
    for (const t of ['4G', '5G', '6G']) {
      const cs = topo.cells.filter((c) => c.tech === t)
      let down = 0, atRisk = 0
      for (const c of cs) { const s = stateAt(c.id); if (s.down) down++; else if (s.level === 'ELEVE' || s.level === 'CRITIQUE') atRisk++ }
      out[t] = { down, atRisk, availability: 100 * (1 - down / cs.length) }
    }
    return out
  }, [tl, stateAt, topo])

  // détail de la cellule sélectionnée
  useEffect(() => {
    if (!selected) { setDetail(null); setPred(null); return }
    let dead = false
    setPred(null)
    api.cell(selected).then((d) => !dead && setDetail(d)).catch(() => {})
    api.prediction(selected).then((p) => !dead && setPred(p)).catch(() => {})
    return () => { dead = true }
  }, [selected, tl?.now])

  const pick = useCallback((id) => {
    setSelected(id)
    const c = topo?.cells.find((x) => x.id === id)
    const s = topo?.sites.find((x) => x.id === c?.site_id)
    if (s) setFlyTo({ lat: s.lat, lon: s.lon, n: Date.now() })
  }, [topo])

  const advance = async () => {
    try {
      await api.advance(1)
      const t = await refresh()
      setCursor(t.now)
    } catch (e) { if (e.status === 401) { auth.set(null); setUser(null); setLoginOpen(true) } }
  }
  const doLogin = async (u, p) => {
    try {
      const r = await api.login(u, p)
      auth.set(r.access_token); setUser({ username: u, role: r.role }); setLoginOpen(false); setLoginErr('')
    } catch { setLoginErr('Identifiants incorrects.') }
  }

  const markerPos = detail && tl ? Math.max(0, Math.min(1, (cursor - (tl.now - 71)) / 71)) : null

  return (
    <div className="app">
      <MapView onSatError={() => setSatErr(true)} topo={topo} stateAt={stateAt} selected={selected} onSelect={pick} layers={layers} view3d={view3d} orbit={orbit} resetKey={resetKey} flyTo={flyTo} />
      <div className="vignette" />
      <div className="topleft">
        <Brand />
        <TechCards cards={cards} layers={layers} setLayers={setLayers} />
        <Alarms alarms={alarms} onPick={pick} />
      </div>
      <div className="controls panel">
        <button className={view3d ? 'on' : ''} onClick={() => setView3d(!view3d)}>{view3d ? '3D' : '2D'}</button>
        <button className={orbit ? 'on' : ''} onClick={() => setOrbit(!orbit)}>Orbite</button>
        <button onClick={() => setResetKey((k) => k + 1)}>Recentrer</button>
        {user ? <button onClick={() => { auth.set(null); setUser(null) }} title="Déconnexion">{user.username}</button> : <button onClick={() => setLoginOpen(true)}>Connexion</button>}
      </div>
      {detail && <Inspector detail={detail} pred={pred} marker={markerPos} onClose={() => setSelected(null)} />}
      <Deck tl={tl} cursor={cursor ?? 0} setCursor={setCursor} playing={playing} setPlaying={setPlaying} speed={speed} setSpeed={setSpeed}
        live={live} onLive={() => { setPlaying(false); setCursor(tl.now) }} onAdvance={advance} user={user} onLogin={() => setLoginOpen(true)} />
      {apiErr && <div className="banner">{apiErr}</div>}
      {satErr && !apiErr && <div className="banner warn">Imagerie Sentinel-2 inaccessible — vérifiez votre connexion Internet.</div>}
      {loginOpen && <Login onSubmit={doLogin} onCancel={() => setLoginOpen(false)} error={loginErr} />}
    </div>
  )
}

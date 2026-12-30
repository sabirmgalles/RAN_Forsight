// Panneaux de l'interface RAN Foresight 4D.
// Created By Sabir MGALLES
import { useEffect, useRef, useState } from 'react'
import { TECH, RISK, LEVEL_LABEL, RANK } from './risk.js'

export function Logo({ size = 40 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <polygon points="20,2 36,11 36,29 20,38 4,29 4,11" fill="#0A1230" stroke="#2F9BFF" strokeWidth="1.6" />
      <path d="M11 25a12 12 0 0 1 18 0" fill="none" stroke="#2F9BFF" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M14.2 21a7.6 7.6 0 0 1 11.6 0" fill="none" stroke="#D13CFF" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M17.2 17.2a3.2 3.2 0 0 1 5.6 0" fill="none" stroke="#20E3B2" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="20" cy="28.5" r="1.8" fill="#EAF3FF" />
    </svg>
  )
}

export function Brand() {
  return (
    <div className="brand">
      <Logo />
      <div>
        <h1>RAN Foresight <span className="four">4D</span></h1>
        <p>Predictive Network Intelligence</p>
      </div>
    </div>
  )
}

export function TechCards({ cards, layers, setLayers }) {
  return (
    <section className="panel techs">
      {['4G', '5G', '6G'].map((t) => {
        const c = cards[t]
        if (!c) return null
        const on = layers[t]
        return (
          <button key={t} className={`tech ${on ? '' : 'off'}`} style={{ '--tc': TECH[t].color }} onClick={() => setLayers({ ...layers, [t]: !on })} aria-pressed={on}>
            <div className="tech-head">
              <span className="tech-name">{t}</span>
              <span className="tech-sub">{t === '6G' ? 'Pilote simulé' : t === '5G' ? 'NR · 3,5 GHz' : 'LTE · 1800 MHz'}</span>
            </div>
            <div className="tech-body">
              <div><b>{c.availability.toFixed(1)}</b><small>% dispo</small></div>
              <div className={c.atRisk ? 'warn' : ''}><b>{c.atRisk}</b><small>à risque</small></div>
              <div className={c.down ? 'bad' : ''}><b>{c.down}</b><small>en panne</small></div>
            </div>
            <div className="tech-bar"><i style={{ width: `${c.availability}%` }} /></div>
          </button>
        )
      })}
    </section>
  )
}

export function Alarms({ alarms, onPick }) {
  return (
    <section className="panel alarms">
      <header><h2>Alertes</h2><span className="count">{alarms.length}</span></header>
      <ul>
        {alarms.slice(0, 12).map((a) => (
          <li key={a.id}>
            <button onClick={() => onPick(a.cell_id)}>
              <span className="pip" style={{ background: a.kind === 'PANNE' ? RISK.PANNE : RISK.ELEVE, boxShadow: `0 0 0 3px ${a.kind === 'PANNE' ? '#FF1F4B55' : '#FF6A3D33'}` }} />
              <span className="al-main">
                <span className="mono">{a.cell_id}</span>
                <span className="al-msg">{a.kind === 'PANNE' ? 'Hors service' : `Risque ${Math.round(a.probability * 100)} %`}</span>
              </span>
              <time>{new Date(a.ts).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })}</time>
            </button>
          </li>
        ))}
        {!alarms.length && <li className="empty">Aucune alerte.</li>}
      </ul>
    </section>
  )
}

function Gauge({ p, level, down }) {
  const col = down ? RISK.PANNE : RISK[level]
  const a = Math.PI * (1 - Math.min(1, p))
  const R = 52
  const x = 64 + R * Math.cos(a), y = 64 - R * Math.sin(a)
  return (
    <svg viewBox="0 0 128 76" className="gauge" role="img" aria-label={`Probabilité de panne ${Math.round(p * 100)} %`}>
      <path d="M12 64A52 52 0 0 1 116 64" fill="none" stroke="#1A2A5A" strokeWidth="10" strokeLinecap="round" />
      <path d={`M12 64A52 52 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}`} fill="none" stroke={col} strokeWidth="10" strokeLinecap="round" style={{ filter: `drop-shadow(0 0 6px ${col}88)` }} />
      <text x="64" y="58" textAnchor="middle" className="g-num">{Math.round(p * 100)}<tspan fontSize="13">%</tspan></text>
    </svg>
  )
}

function Spark({ data, color = '#7FD6FF', h = 34, marker }) {
  if (!data?.length) return null
  const mn = Math.min(...data), mx = Math.max(...data), r = mx - mn || 1
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * 100},${h - 3 - ((v - mn) / r) * (h - 8)}`).join(' ')
  return (
    <svg viewBox={`0 0 100 ${h}`} preserveAspectRatio="none" className="spark">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
      {marker != null && <line x1={marker * 100} x2={marker * 100} y1="0" y2={h} stroke="#EAF3FF55" vectorEffect="non-scaling-stroke" />}
    </svg>
  )
}

const KPI_ROWS = [
  ['rsrp_dbm', 'RSRP', 'dBm'], ['sinr_db', 'SINR', 'dB'], ['cpu_load_pct', 'CPU', '%'], ['temperature_c', 'Température', '°C'], ['drop_call_rate', 'Drop call', '%'],
]

export function Inspector({ detail, pred, onClose, marker, loading }) {
  if (!detail) return null
  const tc = TECH[detail.tech].color
  const lvl = detail.down ? 'PANNE' : detail.level
  return (
    <aside className="panel inspector" style={{ '--tc': tc }}>
      <button className="close" onClick={onClose} aria-label="Fermer">×</button>
      <div className="insp-head">
        <span className="chip" style={{ background: tc }}>{detail.tech}</span>
        <div>
          <h2 className="mono">{detail.id}</h2>
          <p>{detail.site_name} · {detail.node} · {detail.band}</p>
        </div>
      </div>
      <Gauge p={detail.down ? 1 : detail.probability} level={detail.level} down={detail.down} />
      <div className="lvl" style={{ color: detail.down ? '#FF6A87' : RISK[detail.level] }}>{LEVEL_LABEL[lvl]} <small>{detail.down ? 'panne en cours' : 'risque de panne dans les 6 h'}</small></div>

      <h3>Pourquoi cette alerte</h3>
      {pred ? (
        <ul className="factors">
          {pred.factors.slice(0, 4).map((f) => (
            <li key={f.feature}>
              <div className="f-top"><span>{f.label}</span><span className="mono">{f.value}</span></div>
              <div className="f-bar"><i style={{ width: `${Math.max(3, f.share * 100)}%`, background: f.contribution > 0 ? '#FF6A3D' : '#5CC8FF' }} /></div>
              <small>{Math.round(f.share * 100)} % · {f.direction} <span className="ref">(réf. {f.reference})</span></small>
            </li>
          ))}
        </ul>
      ) : <p className="muted">{loading ? 'Analyse…' : '—'}</p>}

      {pred && (
        <>
          <h3>Attention du modèle sur 24 h</h3>
          <div className="attn">{pred.attention.map((a, i) => <i key={i} style={{ opacity: 0.15 + (a / Math.max(...pred.attention)) * 0.85 }} />)}</div>
          <div className="action"><b>Action recommandée</b><p>{pred.action}</p></div>
        </>
      )}

      <h3>Probabilité · 72 h</h3>
      <Spark data={detail.series.probability} color={RISK.ELEVE} h={40} marker={marker} />
      <div className="kpi-grid">
        {KPI_ROWS.map(([k, label, unit]) => (
          <div key={k}>
            <div className="k-top"><span>{label}</span><b className="mono">{detail.kpis[k]}<small>{unit}</small></b></div>
            <Spark data={detail.series[k]} color={tc} h={22} />
          </div>
        ))}
      </div>
    </aside>
  )
}

export function Deck({ tl, cursor, setCursor, playing, setPlaying, speed, setSpeed, live, onLive, onAdvance, user, onLogin }) {
  const cv = useRef(null)
  useEffect(() => {
    if (!tl || !cv.current) return
    const c = cv.current, dpr = window.devicePixelRatio || 1
    const W = c.clientWidth, H = c.clientHeight
    c.width = W * dpr; c.height = H * dpr
    const g = c.getContext('2d'); g.scale(dpr, dpr)
    g.clearRect(0, 0, W, H)
    const n = tl.ts.length, rows = ['4G', '5G', '6G'], rh = H / 3, cw = W / n
    const idx = (t) => tl.cell_ids.map((id, i) => (id.includes(`-${t}-`) ? i : -1)).filter((i) => i >= 0)
    rows.forEach((t, r) => {
      const ids = idx(t)
      for (let k = 0; k < n; k++) {
        let mx = 0, down = 0
        for (const i of ids) { mx = Math.max(mx, tl.probs[i][k]); down += tl.down[i][k] }
        let col
        if (down) col = RISK.PANNE
        else if (mx >= Math.min(0.97, tl.threshold + 0.12)) col = RISK.CRITIQUE
        else if (mx >= tl.threshold) col = RISK.ELEVE
        else if (mx >= tl.threshold / 2) col = RISK.MODERE
        else col = null
        g.fillStyle = col || TECH[t].color + '30'
        g.fillRect(k * cw + 0.5, r * rh + 2, cw - 1, rh - 4)
        if (down) { g.fillStyle = '#FF1F4B'; g.fillRect(k * cw + 0.5, r * rh + 2, cw - 1, 3) }
      }
    })
  }, [tl])
  if (!tl) return null
  const n = tl.ts.length
  const k = cursor - tl.start_t
  const when = new Date(tl.ts[Math.max(0, Math.min(n - 1, k))])
  const fmt = when.toLocaleString('fr-FR', { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
  return (
    <footer className="deck">
      <div className="deck-ctl">
        <button className="play" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Pause' : 'Lecture'}>{playing ? '❚❚' : '▶'}</button>
        <div className="speeds" role="group" aria-label="Vitesse">
          {[1, 2, 4].map((s) => <button key={s} className={speed === s ? 'on' : ''} onClick={() => setSpeed(s)}>{s}×</button>)}
        </div>
        <div className="clock"><b>{fmt}</b><small>{live ? 'Direct (simulation)' : `il y a ${tl.now - cursor} h`}</small></div>
        <button className={`livebtn ${live ? 'on' : ''}`} onClick={onLive}>Direct</button>
        <button className="adv" onClick={user ? onAdvance : onLogin} title="Avancer la simulation d'une heure">{user ? '+1 h' : 'Se connecter'}</button>
      </div>
      <div className="strip">
        <div className="rowlabels"><span style={{ color: TECH['4G'].color }}>4G</span><span style={{ color: TECH['5G'].color }}>5G</span><span style={{ color: TECH['6G'].color }}>6G</span></div>
        <div className="strip-main">
          <canvas ref={cv} />
          <input type="range" min={tl.start_t} max={tl.now} value={cursor} onChange={(e) => { setPlaying(false); setCursor(+e.target.value) }} aria-label="Remonter dans le temps" />
          <div className="playhead" style={{ left: `${((k + 0.5) / n) * 100}%` }} />
        </div>
      </div>
      <div className="legend">
        <span><i style={{ background: RISK.MODERE }} />Modéré</span>
        <span><i style={{ background: RISK.ELEVE }} />Élevé</span>
        <span><i style={{ background: RISK.CRITIQUE }} />Critique</span>
        <span><i style={{ background: RISK.PANNE }} />Hors service</span>
        <span className="sig">Created By Sabir MGALLES</span>
      </div>
    </footer>
  )
}

export function Login({ onSubmit, onCancel, error }) {
  const [u, setU] = useState('operator'), [p, setP] = useState('')
  return (
    <div className="modal" role="dialog" aria-modal="true">
      <form className="panel login" onSubmit={(e) => { e.preventDefault(); onSubmit(u, p) }}>
        <Logo size={46} />
        <h2>Connexion opérateur</h2>
        <p className="muted">L'avancement de la simulation exige un compte.</p>
        <label>Identifiant<input value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" /></label>
        <label>Mot de passe<input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" autoFocus /></label>
        {error && <div className="err">{error}</div>}
        <div className="row"><button type="button" className="ghost" onClick={onCancel}>Annuler</button><button type="submit" className="primary">Se connecter</button></div>
      </form>
    </div>
  )
}

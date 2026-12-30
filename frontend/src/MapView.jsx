// Carte 3D/4D : imagerie Sentinel-2 (EOX s2cloudless) + relief + tours et secteurs extrudés.
// Created By Sabir MGALLES
import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import { TECH, RISK, RANK } from './risk.js'

const SAT_URL = import.meta.env.VITE_SAT_TILES || 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2020_3857/default/g/{z}/{y}/{x}.jpg'
const DEM_URL = import.meta.env.VITE_DEM_TILES || 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'
const ATTRIB =
  'Sentinel-2 cloudless – <a href="https://s2maps.eu" target="_blank">s2maps.eu</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2020) · Relief : Mapzen/AWS Terrain Tiles'

export const HOME = { center: [10.25, 36.815], zoom: 11.7, pitch: 58, bearing: -18 }

function wedge(lon, lat, radius, az, width = 62, steps = 14) {
  const dlat = radius / 111320
  const dlon = radius / (111320 * Math.cos((lat * Math.PI) / 180))
  const pts = [[lon, lat]]
  for (let i = 0; i <= steps; i++) {
    const a = ((az - width / 2 + (width * i) / steps) * Math.PI) / 180
    pts.push([lon + Math.sin(a) * dlon, lat + Math.cos(a) * dlat])
  }
  pts.push([lon, lat])
  return [pts]
}
function square(lon, lat, m = 70) {
  const dlat = m / 111320, dlon = m / (111320 * Math.cos((lat * Math.PI) / 180))
  return [[[lon - dlon, lat - dlat], [lon + dlon, lat - dlat], [lon + dlon, lat + dlat], [lon - dlon, lat + dlat], [lon - dlon, lat - dlat]]]
}
const empty = { type: 'FeatureCollection', features: [] }

export default function MapView({ onSatError, topo, stateAt, selected, onSelect, layers, view3d, orbit, resetKey, flyTo }) {
  const el = useRef(null)
  const mapRef = useRef(null)
  const markers = useRef({})
  const ready = useRef(false)
  const latest = useRef({})
  latest.current = { topo, stateAt, selected, layers, onSatError }

  useEffect(() => {
    const map = new maplibregl.Map({
      container: el.current,
      style: {
        version: 8,
        sources: {
          sat: { type: 'raster', tiles: [SAT_URL], tileSize: 256, maxzoom: 14, attribution: ATTRIB },
          dem: { type: 'raster-dem', tiles: [DEM_URL], tileSize: 256, maxzoom: 14, encoding: 'terrarium' },
        },
        layers: [
          { id: 'bg', type: 'background', paint: { 'background-color': '#071026' } },
          { id: 'sat', type: 'raster', source: 'sat', paint: { 'raster-saturation': -0.05, 'raster-contrast': 0.12, 'raster-brightness-max': 0.92, 'raster-fade-duration': 250 } },
          { id: 'hill', type: 'hillshade', source: 'dem', paint: { 'hillshade-exaggeration': 0.35, 'hillshade-shadow-color': '#02060f', 'hillshade-highlight-color': '#9fb4d9', 'hillshade-accent-color': '#0a1230' } },
        ],
      },
      ...HOME,
      maxPitch: 80,
      maxZoom: 17.5,
      minZoom: 8,
      attributionControl: { compact: true },
      canvasContextAttributes: { antialias: true, preserveDrawingBuffer: true },
    })
    mapRef.current = map
    window.__map = map
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right')

    map.on('error', (e) => { if (e?.sourceId === 'sat') latest.current.onSatError?.() }) // la carte reste utilisable sans tuiles
    map.on('load', () => {
      try { map.setTerrain({ source: 'dem', exaggeration: 1.5 }) } catch {}
      map.addSource('links', { type: 'geojson', data: empty })
      map.addSource('cells', { type: 'geojson', data: empty })
      map.addSource('towers', { type: 'geojson', data: empty })
      map.addLayer({ id: 'links-glow', type: 'line', source: 'links', paint: { 'line-color': '#5CC8FF', 'line-width': 5, 'line-opacity': 0.12, 'line-blur': 3 } })
      map.addLayer({ id: 'links', type: 'line', source: 'links', paint: { 'line-color': '#7FD6FF', 'line-width': 1.2, 'line-opacity': 0.7, 'line-dasharray': [2, 2] } })
      map.addLayer({
        id: 'cells', type: 'fill-extrusion', source: 'cells',
        paint: {
          'fill-extrusion-color': ['get', 'color'],
          'fill-extrusion-height': ['get', 'height'],
          'fill-extrusion-base': 0,
          'fill-extrusion-opacity': 0.66,
          'fill-extrusion-vertical-gradient': true,
        },
      })
      map.addLayer({
        id: 'cells-sel', type: 'fill-extrusion', source: 'cells', filter: ['==', ['get', 'sel'], true],
        paint: { 'fill-extrusion-color': '#FFFFFF', 'fill-extrusion-height': ['+', ['get', 'height'], 14], 'fill-extrusion-base': ['get', 'height'], 'fill-extrusion-opacity': 0.95 },
      })
      map.addLayer({ id: 'towers', type: 'fill-extrusion', source: 'towers', paint: { 'fill-extrusion-color': '#EAF3FF', 'fill-extrusion-height': 330, 'fill-extrusion-opacity': 0.95 } })
      map.on('click', 'cells', (e) => { const f = e.features?.[0]; if (f) onSelect(f.properties.id) })
      map.on('mouseenter', 'cells', () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', 'cells', () => (map.getCanvas().style.cursor = ''))
      ready.current = true
      redraw()
    })

    function redraw() {
      const { topo, stateAt, selected, layers } = latest.current
      if (!ready.current || !topo || !stateAt) return
      const site = Object.fromEntries(topo.sites.map((s) => [s.id, s]))
      const feats = []
      for (const c of topo.cells) {
        if (!layers[c.tech]) continue
        const s = site[c.site_id]
        const st = stateAt(c.id)
        const color = st.down ? RISK.PANNE : st.level === 'NORMAL' ? TECH[c.tech].color : RISK[st.level]
        feats.push({
          type: 'Feature',
          properties: { id: c.id, color, height: TECH[c.tech].height * (st.down ? 0.4 : 1), sel: c.id === selected },
          geometry: { type: 'Polygon', coordinates: wedge(s.lon, s.lat, c.radius_m, c.azimuth) },
        })
      }
      map.getSource('cells')?.setData({ type: 'FeatureCollection', features: feats })
      map.getSource('towers')?.setData({
        type: 'FeatureCollection',
        features: topo.sites.map((s) => ({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: square(s.lon, s.lat) } })),
      })
      map.getSource('links')?.setData({
        type: 'FeatureCollection',
        features: topo.links.map(([a, b]) => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [[site[a].lon, site[a].lat], [site[b].lon, site[b].lat]] } })),
      })
      // étiquettes de sites
      for (const s of topo.sites) {
        const cells = topo.cells.filter((c) => c.site_id === s.id && layers[c.tech])
        let worst = 'NORMAL'
        for (const c of cells) {
          const st = stateAt(c.id)
          const lv = st.down ? 'PANNE' : st.level
          if (RANK[lv] > RANK[worst]) worst = lv
        }
        let m = markers.current[s.id]
        if (!m) {
          const node = document.createElement('button')
          node.className = 'site-pin'
          node.innerHTML = `<span class="ring"></span><span class="dot"></span><span class="nm"></span>`
          node.querySelector('.nm').textContent = s.name
          node.addEventListener('click', () => {
            const { topo: tp, stateAt: sa, layers: ly } = latest.current
            let best = null, bs = -1
            for (const c of tp.cells.filter((c) => c.site_id === s.id && ly[c.tech])) {
              const st = sa(c.id)
              const sc = (st.down ? 10 : 0) + st.probability
              if (sc > bs) { bs = sc; best = c.id }
            }
            if (best) onSelect(best)
          })
          m = markers.current[s.id] = new maplibregl.Marker({ element: node, anchor: 'bottom', offset: [0, -4] }).setLngLat([s.lon, s.lat]).addTo(map)
        }
        const node = m.getElement()
        node.dataset.level = worst
        node.style.display = cells.length ? '' : 'none'
      }
    }
    map.__redraw = redraw
    return () => { map.remove(); mapRef.current = null; markers.current = {}; ready.current = false }
  }, [])

  useEffect(() => { mapRef.current?.__redraw?.() }, [topo, stateAt, selected, layers])

  useEffect(() => {
    const m = mapRef.current
    if (!m) return
    m.easeTo({ pitch: view3d ? 62 : 0, duration: 900 })
    const apply = () => { try { m.setTerrain(view3d ? { source: 'dem', exaggeration: 1.5 } : null) } catch {} }
    m.loaded() ? apply() : m.once('load', apply)
  }, [view3d])

  useEffect(() => {
    const m = mapRef.current
    if (!m || !orbit) return
    let raf, last = performance.now()
    const tick = (now) => {
      const dt = now - last; last = now
      m.setBearing(m.getBearing() + dt * 0.006)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    const stop = () => cancelAnimationFrame(raf)
    return stop
  }, [orbit])

  useEffect(() => { if (resetKey) mapRef.current?.flyTo({ ...HOME, duration: 1600, essential: true }) }, [resetKey])
  useEffect(() => {
    if (flyTo) mapRef.current?.flyTo({ center: [flyTo.lon, flyTo.lat], zoom: 14.2, pitch: 64, bearing: mapRef.current.getBearing() + 20, duration: 1800, essential: true })
  }, [flyTo])

  return <div ref={el} className="map" />
}

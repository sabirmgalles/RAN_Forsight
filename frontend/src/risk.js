// Created By Sabir MGALLES
export const TECH = {
  '4G': { color: '#2F9BFF', label: '4G LTE', height: 45 },
  '5G': { color: '#D13CFF', label: '5G NR', height: 120 },
  '6G': { color: '#20E3B2', label: '6G pilote', height: 210 },
}
export const RISK = {
  NORMAL: '#9FB4D9',
  MODERE: '#FFB020',
  ELEVE: '#FF6A3D',
  CRITIQUE: '#FF1F4B',
  PANNE: '#7A0A24',
}
export const LEVEL_LABEL = { NORMAL: 'Normal', MODERE: 'Modéré', ELEVE: 'Élevé', CRITIQUE: 'Critique', PANNE: 'Hors service' }

export function levelOf(p, thr) {
  const crit = Math.min(0.97, thr + 0.12)
  if (p >= crit) return 'CRITIQUE'
  if (p >= thr) return 'ELEVE'
  if (p >= thr / 2) return 'MODERE'
  return 'NORMAL'
}
export const RANK = { NORMAL: 0, MODERE: 1, ELEVE: 2, CRITIQUE: 3, PANNE: 4 }

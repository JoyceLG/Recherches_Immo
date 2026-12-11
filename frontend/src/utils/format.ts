const euro = new Intl.NumberFormat('fr-FR', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})
const number = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 })
const dateTime = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
const date = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium' })

export const formatPrice = (v: number | null | undefined) => (v == null ? '—' : euro.format(v))
export const formatArea = (v: number | null | undefined) =>
  v == null ? '—' : `${number.format(v)} m²`
export const formatDateTime = (v: string | null | undefined) =>
  v ? dateTime.format(new Date(v)) : '—'
export const formatDate = (v: string | null | undefined) => (v ? date.format(new Date(v)) : '—')

export function formatInterval(minutes: number): string {
  if (minutes % 1440 === 0) return minutes === 1440 ? '1 fois par jour' : `tous les ${minutes / 1440} jours`
  if (minutes % 60 === 0) return minutes === 60 ? 'toutes les heures' : `toutes les ${minutes / 60} h`
  return `toutes les ${minutes} min`
}

export const PROPERTY_TYPE_LABELS: Record<string, string> = {
  maison: 'Maison',
  terrain: 'Terrain',
  appartement: 'Appartement',
  immeuble: 'Immeuble',
  autre: 'Autre',
}

export const SOURCE_KIND_LABELS: Record<string, string> = {
  email_alert: 'Alerte e-mail',
  scraper: 'Site web',
  api: 'API',
}

export const JOB_STATUS: Record<string, { label: string; severity: string }> = {
  running: { label: 'En cours', severity: 'info' },
  success: { label: 'Réussie', severity: 'success' },
  partial: { label: 'Partielle', severity: 'warn' },
  failed: { label: 'Échec', severity: 'danger' },
}

export const INTERVAL_OPTIONS = [
  { label: 'Toutes les 30 min', value: 30 },
  { label: 'Toutes les heures', value: 60 },
  { label: 'Toutes les 2 h', value: 120 },
  { label: 'Toutes les 4 h', value: 240 },
  { label: 'Toutes les 6 h', value: 360 },
  { label: 'Toutes les 12 h', value: 720 },
  { label: '1 fois par jour', value: 1440 },
]

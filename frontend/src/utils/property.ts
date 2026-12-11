import type { PropertyStatus, PropertySummary } from '@/api/types'

export interface StatusMeta {
  label: string
  severity: 'secondary' | 'info' | 'success' | 'warn' | 'danger' | 'contrast'
  icon: string
  color: string
}

// Pipeline de suivi, dans l'ordre (statut commun au foyer).
export const STATUSES: Record<PropertyStatus, StatusMeta> = {
  nouveau: { label: 'Nouveau', severity: 'info', icon: 'pi pi-sparkles', color: '#0284c7' },
  a_consulter: { label: 'À consulter', severity: 'warn', icon: 'pi pi-eye', color: '#d97706' },
  favori: { label: 'Favori', severity: 'success', icon: 'pi pi-star-fill', color: '#16a34a' },
  contacte: { label: 'Contacté', severity: 'contrast', icon: 'pi pi-phone', color: '#7c3aed' },
  visite: { label: 'Visité', severity: 'contrast', icon: 'pi pi-map-marker', color: '#9333ea' },
  offre: { label: 'Offre', severity: 'success', icon: 'pi pi-file-edit', color: '#0f766e' },
  ecarte: { label: 'Écarté', severity: 'secondary', icon: 'pi pi-times', color: '#64748b' },
}

export const STATUS_ORDER = Object.keys(STATUSES) as PropertyStatus[]

export const STATUS_OPTIONS = STATUS_ORDER.map((value) => ({ value, label: STATUSES[value].label }))

/** Baisse de prix en % (positive), ou null s'il n'y a pas eu de baisse. */
export function priceDropPct(p: Pick<PropertySummary, 'price' | 'previous_price'>): number | null {
  if (p.price == null || p.previous_price == null || p.price >= p.previous_price) return null
  return Math.round(((p.previous_price - p.price) / p.previous_price) * 1000) / 10
}

/** « 108 m² · terrain 746 m² · 4 ch. » */
export function propertyFacts(p: PropertySummary): string {
  const nf = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })
  const parts: string[] = []
  if (p.living_area != null) parts.push(`${nf.format(p.living_area)} m²`)
  if (p.land_area != null) parts.push(`terrain ${nf.format(p.land_area)} m²`)
  if (p.rooms != null) parts.push(`${p.rooms} p.`)
  if (p.bedrooms != null) parts.push(`${p.bedrooms} ch.`)
  return parts.join(' · ')
}

export const FEATURE_LABELS: Record<string, string> = {
  garage: 'Garage',
  piscine: 'Piscine',
  plain_pied: 'Plain-pied',
  sous_sol: 'Sous-sol',
  assainissement_collectif: "Tout-à-l'égout",
  jardin: 'Jardin',
}

export const HEATING_LABELS: Record<string, string> = {
  gaz: 'Gaz',
  electrique: 'Électrique',
  pompe_a_chaleur: 'Pompe à chaleur',
  fioul: 'Fioul',
  bois: 'Bois',
}

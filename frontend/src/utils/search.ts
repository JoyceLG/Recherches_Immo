import type { NotifySettings, SearchCriteria, SearchInput, Zone } from '@/api/types'

export function defaultCriteria(): SearchCriteria {
  return {
    property_types: ['maison', 'terrain'],
    zone: { kind: 'departements', codes: ['49'] },
    price: { min: null, max: null },
    living_area: { min: null, max: null },
    rooms_min: null,
    bedrooms_min: null,
    land: { area: { min: null, max: null }, buildable: null, serviced: null, plu_zones: [] },
    energy: {
      dpe_max: null,
      ges_max: null,
      include_unknown: true,
      exclude_works: false,
      year_built_min: null,
    },
    features_required: [],
    heating: [],
    keywords: { include: [], exclude: ['viager'] },
    risks: { exclude_flood_zones: false, exclude_clay_shrink_high: false },
  }
}

export function defaultNotify(): NotifySettings {
  return { channels: ['email', 'telegram'], on_new: 'immediate', price_drop_min_pct: 3 }
}

export function emptySearch(): SearchInput {
  return {
    name: '',
    active: true,
    criteria: defaultCriteria(),
    check_interval_minutes: 120,
    source_ids: null,
    notify: defaultNotify(),
  }
}

/** Fusionne des critères enregistrés avec les valeurs par défaut (champs ajoutés depuis). */
export function withDefaults(criteria: Partial<SearchCriteria>): SearchCriteria {
  const base = defaultCriteria()
  return {
    ...base,
    ...criteria,
    land: { ...base.land, ...criteria.land },
    energy: { ...base.energy, ...criteria.energy },
    keywords: { ...base.keywords, ...criteria.keywords },
    risks: { ...base.risks, ...criteria.risks },
  } as SearchCriteria
}

export function zoneSummary(zone: Zone): string {
  switch (zone.kind) {
    case 'communes': {
      const names = zone.insee_codes.map((c) => zone.labels?.[c] ?? c)
      const all = [...names, ...zone.postal_codes]
      return all.length > 3 ? `${all.slice(0, 3).join(', ')} +${all.length - 3}` : all.join(', ')
    }
    case 'radius':
      return `${zone.radius_km} km autour de ${zone.label}`
    case 'departements':
      return `Département${zone.codes.length > 1 ? 's' : ''} ${zone.codes.join(', ')}`
  }
}

/** Convertit une saisie libre « a, b ; c » en liste propre. */
export function splitList(value: string): string[] {
  return value
    .split(/[,;\n]/)
    .map((v) => v.trim())
    .filter(Boolean)
}

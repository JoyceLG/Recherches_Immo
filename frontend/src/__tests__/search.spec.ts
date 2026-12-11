import { describe, expect, it } from 'vitest'

import { defaultCriteria, splitList, withDefaults, zoneSummary } from '@/utils/search'

describe('utilitaires de recherche', () => {
  it('découpe une saisie libre', () => {
    expect(splitList(' viager, en l’état ;  ,travaux\n')).toEqual(['viager', 'en l’état', 'travaux'])
  })

  it('résume les zones', () => {
    expect(zoneSummary({ kind: 'departements', codes: ['49'] })).toBe('Département 49')
    expect(zoneSummary({ kind: 'radius', label: 'Angers', lat: 47.4, lon: -0.5, radius_km: 20 })).toBe(
      '20 km autour de Angers',
    )
    expect(
      zoneSummary({
        kind: 'communes',
        insee_codes: ['49007', '49015', '49099', '49214'],
        postal_codes: [],
        labels: { '49007': 'Angers', '49015': 'Avrillé' },
      }),
    ).toBe('Angers, Avrillé, 49099 +1')
  })

  it('complète des critères anciens avec les valeurs par défaut', () => {
    const merged = withDefaults({ zone: { kind: 'departements', codes: ['53'] }, energy: { dpe_max: 'D' } } as never)
    expect(merged.zone).toEqual({ kind: 'departements', codes: ['53'] })
    expect(merged.energy.dpe_max).toBe('D')
    expect(merged.energy.include_unknown).toBe(true)
    expect(merged.keywords).toEqual(defaultCriteria().keywords)
  })
})

import { describe, expect, it } from 'vitest'

import type { PropertySummary } from '@/api/types'
import { priceDropPct, propertyFacts, STATUS_ORDER } from '@/utils/property'

const base = {
  living_area: 108,
  land_area: 746,
  rooms: null,
  bedrooms: 4,
} as unknown as PropertySummary

describe('utilitaires des biens', () => {
  it('calcule la baisse de prix', () => {
    expect(priceDropPct({ price: 219000, previous_price: 233200 })).toBe(6.1)
    expect(priceDropPct({ price: 240000, previous_price: 233200 })).toBeNull()
    expect(priceDropPct({ price: 219000, previous_price: null })).toBeNull()
  })

  it('résume les caractéristiques', () => {
    expect(propertyFacts(base)).toBe('108 m² · terrain 746 m² · 4 ch.')
  })

  it('suit le pipeline dans l’ordre', () => {
    expect(STATUS_ORDER[0]).toBe('nouveau')
    expect(STATUS_ORDER.at(-1)).toBe('ecarte')
  })
})

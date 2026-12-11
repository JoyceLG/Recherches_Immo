import { beforeEach, describe, expect, it } from 'vitest'

import { initialResultsQuery, lastResultsQuery, rememberResultsQuery } from '@/utils/resultsMemory'

describe('mémoire des résultats', () => {
  beforeEach(() => sessionStorage.clear())

  it('reprend la dernière vue quand l’URL n’a pas de paramètres', () => {
    rememberResultsQuery({ recherche: '3', vue: 'favoris' })
    expect(lastResultsQuery()).toEqual({ recherche: '3', vue: 'favoris' })
    expect(initialResultsQuery({})).toEqual({ recherche: '3', vue: 'favoris' })
  })

  it('privilégie les paramètres de l’URL', () => {
    rememberResultsQuery({ recherche: '3' })
    expect(initialResultsQuery({ recherche: '5', vue: 'tous' })).toEqual({ recherche: '5', vue: 'tous' })
  })

  it('ignore une valeur illisible', () => {
    sessionStorage.setItem('resultats.vue', '{pas du json')
    expect(lastResultsQuery()).toEqual({})
  })
})

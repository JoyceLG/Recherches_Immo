// Dernière vue des résultats (recherche, onglet, tri, filtres), pour y revenir depuis une fiche
// ou le menu. Gardée pour l'onglet du navigateur (sessionStorage) ; tout échec est ignoré.
import type { LocationQuery } from 'vue-router'

const KEY = 'resultats.vue'

export function rememberResultsQuery(query: Record<string, string>): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(query))
  } catch {
    // stockage indisponible (navigation privée stricte…) : pas de mémoire, rien de grave
  }
}

export function lastResultsQuery(): Record<string, string> {
  try {
    const raw = sessionStorage.getItem(KEY)
    const value: unknown = raw ? JSON.parse(raw) : {}
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      return Object.fromEntries(
        Object.entries(value as Record<string, unknown>).filter(
          (e): e is [string, string] => typeof e[1] === 'string',
        ),
      )
    }
  } catch {
    // valeur illisible : on repart de la vue par défaut
  }
  return {}
}

/** Requête à utiliser à l'ouverture des résultats : celle de l'URL, sinon la dernière vue. */
export function initialResultsQuery(current: LocationQuery): Record<string, string> {
  const fromUrl = Object.fromEntries(
    Object.entries(current).filter((e): e is [string, string] => typeof e[1] === 'string'),
  )
  return Object.keys(fromUrl).length ? fromUrl : lastResultsQuery()
}

import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, ApiError, formatErrorDetail, onUnauthorized } from '@/api/client'

afterEach(() => vi.unstubAllGlobals())

function stubFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), { status }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('client API', () => {
  it('envoie l’en-tête anti-CSRF et le JSON', async () => {
    const fetchMock = stubFetch(200, { ok: true })
    await api.post('/searches', { name: 'x' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/searches')
    expect(init.headers['X-Requested-With']).toBe('fetch')
    expect(init.body).toBe('{"name":"x"}')
  })

  it('ignore les paramètres vides', async () => {
    const fetchMock = stubFetch(200, [])
    await api.get('/listings', { q: '', source_id: null, limit: 25 })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/listings?limit=25')
  })

  it('transforme les erreurs de validation en message lisible', async () => {
    stubFetch(422, { detail: [{ loc: ['body', 'criteria', 'zone'], msg: 'Champ requis' }] })
    await expect(api.post('/searches', {})).rejects.toThrow('criteria › zone : Champ requis')
  })

  it('signale une session expirée', async () => {
    const listener = vi.fn()
    onUnauthorized(listener)
    stubFetch(401, { detail: 'Session expirée.' })
    await expect(api.get('/sources')).rejects.toBeInstanceOf(ApiError)
    expect(listener).toHaveBeenCalledOnce()
    // Pas de redirection pour les échecs de connexion eux-mêmes.
    stubFetch(401, { detail: 'Identifiants invalides.' })
    await expect(api.post('/auth/login', {})).rejects.toThrow('Identifiants invalides.')
    expect(listener).toHaveBeenCalledOnce()
  })

  it('formate les détails inconnus', () => {
    expect(formatErrorDetail({ foo: 1 })).toBe('Erreur inattendue.')
  })
})

// Client HTTP de l'API. Toutes les requêtes passent par ici (cookie de session + en-tête CSRF).

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public details: unknown = null,
  ) {
    super(message)
  }
}

type Listener = () => void
const unauthorizedListeners: Listener[] = []

/** Appelé quand l'API répond 401 (session expirée) : le routeur renvoie vers la connexion. */
export function onUnauthorized(listener: Listener): void {
  unauthorizedListeners.push(listener)
}

export function formatErrorDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const item = d as { loc?: (string | number)[]; msg?: string }
        const loc = (item.loc ?? []).filter((p) => p !== 'body').join(' › ')
        return loc ? `${loc} : ${item.msg}` : (item.msg ?? '')
      })
      .join('\n')
  }
  return 'Erreur inattendue.'
}

export async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  params?: Record<string, string | number | undefined | null>,
): Promise<T> {
  let url = `/api${path}`
  if (params) {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
    }
    const s = qs.toString()
    if (s) url += `?${s}`
  }
  const headers: Record<string, string> = { 'X-Requested-With': 'fetch' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const resp = await fetch(url, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (resp.status === 204) return undefined as T
  const data = await resp.json().catch(() => null)
  if (!resp.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail
    if (resp.status === 401 && !path.startsWith('/auth/')) {
      unauthorizedListeners.forEach((l) => l())
    }
    throw new ApiError(resp.status, formatErrorDetail(detail ?? resp.statusText), detail)
  }
  return data as T
}

export const api = {
  get: <T>(path: string, params?: Record<string, string | number | undefined | null>) =>
    request<T>('GET', path, undefined, params),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  delete: (path: string) => request<void>('DELETE', path),
}

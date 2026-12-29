export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string) {
    super(message)
  }
}

type Params = Record<string, string | number | boolean | string[] | null | undefined>

export async function api<T = void>(path: string, opts: { method?: string; body?: unknown; params?: Params } = {}): Promise<T> {
  const url = new URL('/api' + path, location.origin)
  for (const [k, v] of Object.entries(opts.params ?? {})) {
    if (Array.isArray(v)) v.forEach((x) => url.searchParams.append(k, x))
    else if (v !== null && v !== undefined && v !== '' && v !== false) url.searchParams.set(k, String(v))
  }
  const isForm = opts.body instanceof FormData
  let res: Response
  try {
    res = await fetch(url, {
      method: opts.method ?? (opts.body ? 'POST' : 'GET'),
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'jobhunt', ...(opts.body && !isForm ? { 'Content-Type': 'application/json' } : {}) },
      body: isForm ? (opts.body as FormData) : opts.body ? JSON.stringify(opts.body) : undefined,
    })
  } catch {
    throw new ApiError('Could not reach the server. Check your connection and try again.', 0)
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(data?.detail ?? 'Something went wrong on the server. Try again.', res.status, data?.code)
  return data as T
}

export const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Try again.')

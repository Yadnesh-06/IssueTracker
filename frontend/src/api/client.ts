import { ApiError } from './ApiError'
import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from './tokenStore'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8080'

type RequestOptions = RequestInit & {
  skipAuth?: boolean
  skipRefresh?: boolean
}

type AccessTokenResponse = {
  access_token: string
  token_type: string
}

let refreshPromise: Promise<string> | null = null

let onSessionExpired: (() => void) | null = null

export function setSessionExpiredHandler(
  handler: (() => void) | null,
): void {
  onSessionExpired = handler
}

function buildUrl(path: string): string {
  return `${API_BASE_URL.replace(/\/$/, '')}${path}`
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let errorData: unknown

    try {
      errorData = await response.json()
    } catch {
      errorData = null
    }

    let code = 'REQUEST_FAILED'
    let message = `Request failed with status ${response.status}`
    let details: unknown

    if (
      typeof errorData === 'object' &&
      errorData !== null
    ) {
      const body = errorData as Record<string, unknown>

      const error =
        typeof body.detail === 'object' &&
        body.detail !== null
          ? (body.detail as Record<string, unknown>)
          : body

      if (typeof error.code === 'string') {
        code = error.code
      }

      if (typeof error.message === 'string') {
        message = error.message
      }

      details = error.details ?? error.errors
    }

    throw new ApiError(response.status, code, message, details)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}

export async function refreshAccessToken(): Promise<string> {
  if (refreshPromise) {
    return refreshPromise
  }

  const pending = (async () => {
    const response = await fetch(buildUrl('/api/auth/refresh'), {
      method: 'POST',
      credentials: 'include',
      headers: {
        'X-Request-ID': crypto.randomUUID(),
      },
    })

    const data = await parseResponse<AccessTokenResponse>(response)

    setAccessToken(data.access_token)

    return data.access_token
  })()

  refreshPromise = pending

  try {
    return await pending
  } finally {
    if (refreshPromise === pending) {
      refreshPromise = null
    }
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    skipAuth = false,
    skipRefresh = false,
    headers: customHeaders,
    ...fetchOptions
  } = options

  const headers = new Headers(customHeaders)

  headers.set('X-Request-ID', crypto.randomUUID())

  if (
    typeof fetchOptions.body === 'string' &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json')
  }

  const token = getAccessToken()

  if (!skipAuth && token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(buildUrl(path), {
    ...fetchOptions,
    headers,
    credentials: 'include',
  })

  if (response.status !== 401 || skipAuth || skipRefresh) {
    return parseResponse<T>(response)
  }

  try {
    const newAccessToken = await refreshAccessToken()

    headers.set('Authorization', `Bearer ${newAccessToken}`)

    const retryResponse = await fetch(buildUrl(path), {
      ...fetchOptions,
      headers,
      credentials: 'include',
    })

    return parseResponse<T>(retryResponse)
  } catch (error) {
    // A failed API request is not always an expired session.
    // Only clear the session when refresh authentication fails.
    if (error instanceof ApiError && error.status === 401) {
      clearAccessToken()
      onSessionExpired?.()
    }

    throw error
  }
}


import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { ApiError } from './ApiError'
import {
  apiFetch,
  setSessionExpiredHandler,
} from './client'
import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from './tokenStore'

vi.mock('./tokenStore', () => ({
  getAccessToken: vi.fn(),
  setAccessToken: vi.fn(),
  clearAccessToken: vi.fn(),
}))

const mockGetAccessToken = vi.mocked(getAccessToken)
const mockSetAccessToken = vi.mocked(setAccessToken)
const mockClearAccessToken = vi.mocked(clearAccessToken)

describe('API client token refresh', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetAccessToken.mockReturnValue('expired-token')
  })

  afterEach(() => {
    setSessionExpiredHandler(null)
    vi.unstubAllGlobals()
  })

  it('refreshes the token and retries a failed request', async () => {
    const fetchMock = vi.fn<typeof fetch>()

    fetchMock
      .mockResolvedValueOnce(
        new Response(null, { status: 401 }),
      )
      .mockResolvedValueOnce(
        Response.json({
          access_token: 'new-access-token',
          token_type: 'bearer',
        }),
      )
      .mockResolvedValueOnce(
        Response.json({
          username: 'demo_user',
        }),
      )

    vi.stubGlobal('fetch', fetchMock)

    const user = await apiFetch<{ username: string }>(
      '/api/users/me',
    )

    expect(user.username).toBe('demo_user')
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(mockSetAccessToken).toHaveBeenCalledWith(
      'new-access-token',
    )

    expect(fetchMock.mock.calls[0][0]).toContain(
      '/api/users/me',
    )

    expect(fetchMock.mock.calls[1][0]).toContain(
      '/api/auth/refresh',
    )

    expect(fetchMock.mock.calls[2][0]).toContain(
      '/api/users/me',
    )

    const retryHeaders = new Headers(
      fetchMock.mock.calls[2][1]?.headers,
    )

    expect(retryHeaders.get('Authorization')).toBe(
      'Bearer new-access-token',
    )
  })

  it('clears the session when refresh authentication fails', async () => {
    const fetchMock = vi.fn<typeof fetch>()

    fetchMock
      .mockResolvedValueOnce(
        new Response(null, { status: 401 }),
      )
      .mockResolvedValueOnce(
        Response.json(
          { detail: 'Invalid refresh token' },
          { status: 401 },
        ),
      )

    vi.stubGlobal('fetch', fetchMock)

    const onSessionExpired = vi.fn()
    setSessionExpiredHandler(onSessionExpired)

    await expect(
      apiFetch('/api/users/me'),
    ).rejects.toBeInstanceOf(ApiError)

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(mockClearAccessToken).toHaveBeenCalledOnce()
    expect(onSessionExpired).toHaveBeenCalledOnce()
  })

  it('leaves multipart content type to the browser for file uploads', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      Response.json({ ok: true }),
    )
    vi.stubGlobal('fetch', fetchMock)
    const body = new FormData()
    body.append('file', new File(['image'], 'avatar.png', { type: 'image/png' }))

    await apiFetch('/api/users/me/profile-picture', {
      method: 'PUT',
      body,
    })

    const requestHeaders = new Headers(fetchMock.mock.calls[0][1]?.headers)
    expect(requestHeaders.has('Content-Type')).toBe(false)
    expect(fetchMock.mock.calls[0][1]?.body).toBe(body)
  })
})

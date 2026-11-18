
import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import { AuthProvider } from './AuthContext'
import { useAuth } from './useAuth'
import * as authApi from '../api/auth_frontend'
import * as apiClient from '../api/client'

vi.mock('../api/auth_frontend', () => ({
  getCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
}))

vi.mock('../api/client', () => ({
  refreshAccessToken: vi.fn(),
  setSessionExpiredHandler: vi.fn(),
}))

vi.mock('../api/tokenStore', () => ({
  clearAccessToken: vi.fn(),
}))

const mockRefresh = vi.mocked(apiClient.refreshAccessToken)
const mockGetCurrentUser = vi.mocked(authApi.getCurrentUser)

function AuthStatus() {
  const { isAuthenticated, isLoading, user } = useAuth()

  if (isLoading) {
    return <p>Loading session</p>
  }

  return (
    <p>
      {isAuthenticated
        ? `Authenticated as ${user?.username}`
        : 'Not authenticated'}
    </p>
  )
}

function renderAuthProvider() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AuthStatus />
      </AuthProvider>
    </QueryClientProvider>,
  )
}

describe('AuthProvider session restoration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('restores an authenticated session', async () => {
    mockRefresh.mockResolvedValue('new-access-token')
    mockGetCurrentUser.mockResolvedValue({
      id: 'user-123',
      username: 'demo_user',
      email: 'demo@example.com',
      display_name: 'Demo User',
      status: 'active',
      created_at: '2026-11-18T00:00:00Z',
    })

    renderAuthProvider()

    await waitFor(() => {
      expect(
        screen.getByText('Authenticated as demo_user'),
      ).toBeInTheDocument()
    })

    expect(mockRefresh).toHaveBeenCalled()
    expect(mockGetCurrentUser).toHaveBeenCalled()
  })

  it('clears the session when refresh fails', async () => {
    mockRefresh.mockRejectedValue(new Error('Invalid refresh token'))

    renderAuthProvider()

    await waitFor(() => {
      expect(
        screen.getByText('Not authenticated'),
      ).toBeInTheDocument()
    })

    expect(mockGetCurrentUser).not.toHaveBeenCalled()
  })
})

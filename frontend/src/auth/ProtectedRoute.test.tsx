
import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

import { ProtectedRoute } from './ProtectedRoute'
import { useAuth } from './useAuth'

vi.mock('./useAuth', () => ({
  useAuth: vi.fn(),
}))

const mockUseAuth = vi.mocked(useAuth)

function renderProtectedRoute() {
  return render(
    <MemoryRouter initialEntries={['/projects']}>
      <Routes>
        <Route path="/login" element={<h1>Login Page</h1>} />
        <Route element={<ProtectedRoute />}>
          <Route path="/projects" element={<h1>Projects Page</h1>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('ProtectedRoute', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows a loading message while restoring the session', () => {
    mockUseAuth.mockReturnValue({
      user: null,
      isAuthenticated: false,
      isLoading: true,
      login: vi.fn(),
      updateUser: vi.fn(),
      logout: vi.fn(),
    })

    renderProtectedRoute()

    expect(
      screen.getByText('Restoring your session...'),
    ).toBeInTheDocument()
  })

  it('redirects unauthenticated users to login', () => {
    mockUseAuth.mockReturnValue({
      user: null,
      isAuthenticated: false,
      isLoading: false,
      login: vi.fn(),
      updateUser: vi.fn(),
      logout: vi.fn(),
    })

    renderProtectedRoute()

    expect(
      screen.getByText('Login Page'),
    ).toBeInTheDocument()
  })

  it('allows authenticated users to access protected pages', () => {
    mockUseAuth.mockReturnValue({
      user: {
        id: 'test-user-id',
        username: 'demo_user',
        email: 'demo@example.com',
        display_name: 'Demo User',
        status: 'active',
        created_at: '2026-11-18T00:00:00Z',
      },
      isAuthenticated: true,
      isLoading: false,
      login: vi.fn(),
      updateUser: vi.fn(),
      logout: vi.fn(),
    })

    renderProtectedRoute()

    expect(
      screen.getByText('Projects Page'),
    ).toBeInTheDocument()
  })
})

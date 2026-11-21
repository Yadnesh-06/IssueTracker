import { cleanup, render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { routes } from './router'

vi.mock('./auth/useAuth', () => ({
  useAuth: () => ({ user: null, isAuthenticated: false, isLoading: false }),
}))

afterEach(cleanup)

it.each([
  '/projects',
  '/issues?project=project-id',
  '/backlog?project=project-id',
  '/board?project=project-id',
  '/projects/project-id/issues/new',
  '/issues/issue-id',
  '/issues/issue-id/edit',
])('requires authentication for %s', async (path) => {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
})

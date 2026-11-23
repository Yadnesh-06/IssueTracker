import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { routes } from './router'

const auth = vi.hoisted(() => ({ user: null, isAuthenticated: false, isLoading: false }))
vi.mock('./auth/useAuth', () => ({ useAuth: () => auth }))

afterEach(() => {
  cleanup()
  auth.isAuthenticated = false
  vi.unstubAllGlobals()
})

it.each([
  '/projects',
  '/profile',
  '/issues?project=project-id',
  '/backlog?project=project-id',
  '/board?project=project-id',
  '/projects/project-id/backlog',
  '/projects/project-id/board',
  '/projects/project-id/issues/new',
  '/issues/issue-id',
  '/issues/issue-id/edit',
])('requires authentication for %s', async (path) => {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/login')
})

it.each(['board', 'backlog'])('redirects a legacy %s link to its project screen', async (view) => {
  auth.isAuthenticated = true
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
  const router = createMemoryRouter(routes, { initialEntries: [`/${view}?project=project-id`] })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  await waitFor(() => expect(router.state.location.pathname).toBe(`/projects/project-id/${view}`))
})

it('offers a project picker when the board link has no project', async () => {
  auth.isAuthenticated = true
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
  const router = createMemoryRouter(routes, { initialEntries: ['/board'] })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  expect(await screen.findByRole('link', { name: 'Choose a project' })).toHaveAttribute('href', '/projects')
})

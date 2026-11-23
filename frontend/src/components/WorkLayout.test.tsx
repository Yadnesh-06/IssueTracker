import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, useOutletContext } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { listProjects, type Project } from '../api/projects'
import { WorkLayout } from './WorkLayout'

vi.mock('../api/projects', () => ({ listProjects: vi.fn() }))
vi.mock('../auth/useAuth', () => ({ useAuth: () => ({ user: { username: 'developer' } }) }))
vi.mock('./NotificationBell', () => ({ NotificationBell: () => null }))

afterEach(cleanup)

function ScopedPage() {
  const { project } = useOutletContext<{ project?: Project }>()
  return <h1>{project?.name ?? 'Issues'}</h1>
}

it('resolves a project beyond the shortcuts on a direct link and highlights it', async () => {
  const firstPage: Project[] = Array.from({ length: 21 }, (_, index) => ({
    id: `project-${index}`,
    key: 'WORK',
    name: `Project ${index}`,
    issue_counter: 0,
    created_by: null,
    created_at: '2026-01-01T00:00:00Z',
  }))
  const directProject = { ...firstPage[0], id: 'direct-project', name: 'Direct project' }
  vi.mocked(listProjects).mockImplementation(async (_, offset) =>
    offset === 0 ? firstPage : [firstPage[20], directProject],
  )
  const router = createMemoryRouter([{
    element: <WorkLayout />,
    children: [{ path: '/issues', element: <ScopedPage /> }],
  }], { initialEntries: ['/issues?project=direct-project'] })

  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { staleTime: 60_000 } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )

  expect(await screen.findByRole('heading', { name: 'Direct project' })).toBeVisible()
  const shortcuts = within(screen.getByRole('navigation', { name: 'Project shortcuts' }))
  expect(shortcuts.getByRole('link', { name: 'Direct project' })).toHaveAttribute('aria-current', 'page')
  expect(vi.mocked(listProjects).mock.calls.map(([limit, offset]) => [limit, offset])).toEqual([[21, 0], [21, 20]])
})

it('makes the account profile clickable from the header', () => {
  vi.mocked(listProjects).mockResolvedValue([])
  const router = createMemoryRouter([{
    element: <WorkLayout />,
    children: [{ path: '/issues', element: <ScopedPage /> }],
  }], { initialEntries: ['/issues'] })

  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )

  expect(screen.getByRole('link', { name: 'developer profile' })).toHaveAttribute('href', '/profile')
})

it.each([
  '/projects/project/backlog',
  '/projects/project/board',
  '/projects/project/members',
])('keeps account and logout controls in the shared header at %s', async (path) => {
  vi.mocked(listProjects).mockResolvedValue([])
  const router = createMemoryRouter([{
    element: <WorkLayout />,
    children: [
      { path: '/projects/:projectId/backlog', element: <ScopedPage /> },
      { path: '/projects/:projectId/board', element: <ScopedPage /> },
      { path: '/projects/:projectId/members', element: <ScopedPage /> },
    ],
  }], { initialEntries: [path] })

  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )

  expect(await screen.findByRole('link', { name: 'developer profile' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Logout' })).toBeVisible()
  expect(screen.getByText('D')).toBeInTheDocument()
})

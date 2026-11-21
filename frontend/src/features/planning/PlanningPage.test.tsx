import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { setAccessToken } from '../../api/tokenStore'
import { deferred } from '../../test/deferred'
import { issueFixture } from '../issues/issueFixture'
import { PlanningPage } from './PlanningPage'
import { listProjectBoardIssues, projectBoardAdapter } from './planningAdapters'

afterEach(() => {
  cleanup()
  setAccessToken(null)
  vi.unstubAllGlobals()
})

function renderPlanning(view: 'backlog' | 'board', {
  path = `/${view}?project=project-id`,
  fetchMock = vi.fn<typeof fetch>(),
} = {}) {
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('planning-token')
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <PlanningPage view={view} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return fetchMock
}

it('keeps backlog membership unavailable and links to the same project board', () => {
  const fetchMock = renderPlanning('backlog')
  expect(screen.getByRole('heading', { name: 'Backlog' })).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Backlog issues unavailable' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Sprint board' })).toHaveAttribute('href', '/board?project=project-id')
  expect(fetchMock).not.toHaveBeenCalled()
})

it('asks for a project before loading a board', () => {
  const fetchMock = renderPlanning('board', { path: '/board' })
  expect(screen.getByRole('link', { name: 'Choose a project' })).toHaveAttribute('href', '/projects')
  expect(fetchMock).not.toHaveBeenCalled()
})

it('shows loading, explains disabled sprint controls, and groups project issues by status', async () => {
  const request = deferred<Response>()
  const fetchMock = renderPlanning('board', { fetchMock: vi.fn<typeof fetch>().mockReturnValue(request.promise) })
  expect(screen.getByRole('status')).toHaveTextContent('Loading project issues')
  expect(screen.getByRole('heading', { name: 'Sprint issues unavailable' })).toBeVisible()
  for (const name of ['Start Sprint', 'Complete Sprint']) {
    const button = screen.getByRole('button', { name })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription(/lifecycle APIs/)
  }
  request.resolve(Response.json({
    items: [issueFixture, { ...issueFixture, id: 'second', key: 'TEAM-23', title: 'Review logs', status: 'in_review' }],
    total: 2,
  }))
  const todo = await screen.findByRole('region', { name: 'To Do' })
  expect(within(todo).getByRole('link', { name: /Fix login/ })).toHaveAttribute('href', '/issues/issue-id')
  expect(within(screen.getByRole('region', { name: 'In Review' })).getByText('Review logs')).toBeVisible()
  expect(within(screen.getByRole('region', { name: 'Done' })).getByText('No issues')).toBeVisible()
  expect(within(todo).getByRole('button', { name: 'Move TEAM-21' })).toBeEnabled()
  const [url, options] = fetchMock.mock.calls[0]
  expect(new URL(String(url)).pathname).toBe('/api/issues')
  expect(new URL(String(url)).searchParams).toEqual(new URLSearchParams('project=project-id&limit=100&offset=0&order=rank'))
  expect(new Headers(options?.headers).get('Authorization')).toBe('Bearer planning-token')
})

it('reports a fetch error and allows retrying to an empty board', async () => {
  const fetchMock = vi.fn<typeof fetch>().mockImplementationOnce(async () => Response.json({
    code: 'UNAVAILABLE', message: 'Issue Service unavailable',
  }, { status: 503 })).mockImplementation(async () => Response.json({ items: [], total: 0 }))
  renderPlanning('board', { fetchMock })
  expect(await screen.findByRole('alert')).toHaveTextContent('Issue Service unavailable')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findAllByText('No issues')).toHaveLength(4)
})

it('retrieves the next issue page using the server ordering and project scope', async () => {
  const first = Array.from({ length: 100 }, (_, index) => ({ ...issueFixture, id: String(index) }))
  const fetchMock = vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => Response.json({ items: first, total: 101 }))
    .mockImplementationOnce(async () => Response.json({ items: [issueFixture], total: 101 }))
  vi.stubGlobal('fetch', fetchMock)

  expect(await listProjectBoardIssues('project-id')).toEqual([...first, issueFixture])
  const pages = fetchMock.mock.calls.map(([url]) => new URL(String(url)).searchParams)
  expect(pages.map((params) => params.get('offset'))).toEqual(['0', '100'])
  expect(pages.every((params) => params.get('project') === 'project-id' && params.get('order') === 'rank')).toBe(true)
})

it('uses the authenticated issue patch contract and rejects an unexpected success response', async () => {
  const fetchMock = vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => Response.json({ ...issueFixture, status: 'done' }))
    .mockImplementationOnce(async () => Response.json(issueFixture))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('planning-token')
  await expect(projectBoardAdapter.changeStatus(issueFixture.id, 'done')).resolves.toBeUndefined()
  await expect(projectBoardAdapter.changeStatus(issueFixture.id, 'done')).rejects.toThrow('Unexpected issue status response')
  const [url, options] = fetchMock.mock.calls[0]
  expect(new URL(String(url)).pathname).toBe('/api/issues/issue-id')
  expect(options).toMatchObject({ method: 'PATCH', body: '{"status":"done"}' })
  expect(new Headers(options?.headers).get('Authorization')).toBe('Bearer planning-token')
  expect(projectBoardAdapter.reorder).toBeUndefined()
})

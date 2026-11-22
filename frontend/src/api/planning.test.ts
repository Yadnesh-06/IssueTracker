import { afterEach, expect, it, vi } from 'vitest'
import { issueFixture } from '../features/issues/issueFixture'
import { getProjectIssues, rankIssue, updateIssueStatus } from './issues'
import { completeSprint, getProjectSprints, startSprint } from './sprints'
import { setAccessToken } from './tokenStore'

afterEach(() => {
  setAccessToken(null)
  vi.unstubAllGlobals()
})

it('paginates issues using the sprint filter, server ordering, and project scope', async () => {
  const first = Array.from({ length: 100 }, (_, index) => ({ ...issueFixture, id: String(index) }))
  const fetchMock = vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => Response.json({ items: first, total: 101, limit: 100, offset: 0 }))
    .mockImplementationOnce(async () => Response.json({ items: [issueFixture], total: 101, limit: 100, offset: 100 }))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('planning-token')

  expect(await getProjectIssues({ projectId: 'project-id', sprint: 'none' })).toEqual([...first, issueFixture])
  const pages = fetchMock.mock.calls.map(([url]) => new URL(String(url)))
  expect(pages.map((url) => url.searchParams.get('offset'))).toEqual(['0', '100'])
  for (const [index, url] of pages.entries()) {
    expect(url.pathname).toBe('/api/issues')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      project: 'project-id', sprint: 'none', limit: '100', order: 'rank', offset: String(index * 100),
    })
    expect(new Headers(fetchMock.mock.calls[index][1]?.headers).get('Authorization')).toBe('Bearer planning-token')
  }
})

it('uses the authenticated issue PATCH contracts', async () => {
  const fetchMock = vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => Response.json({ ...issueFixture, status: 'done' }))
    .mockImplementationOnce(async () => Response.json({ id: issueFixture.id, rank: 'b0' }))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('planning-token')

  await expect(updateIssueStatus(issueFixture.id, 'done')).resolves.toMatchObject({ status: 'done' })
  await expect(rankIssue(issueFixture.id, { before_id: 'next', after_id: null }))
    .resolves.toEqual({ id: issueFixture.id, rank: 'b0' })

  expect(fetchMock.mock.calls.map(([url, options]) => ({
    path: new URL(String(url)).pathname,
    method: options?.method,
    body: options?.body,
    token: new Headers(options?.headers).get('Authorization'),
  }))).toEqual([
    { path: '/api/issues/issue-id', method: 'PATCH', body: '{"status":"done"}', token: 'Bearer planning-token' },
    { path: '/api/issues/issue-id/rank', method: 'PATCH', body: '{"before_id":"next","after_id":null}', token: 'Bearer planning-token' },
  ])
})

it('uses project-scoped sprint listing and the lifecycle POST contracts', async () => {
  const active = { id: 'sprint-id', project_id: 'project-id', state: 'active' }
  const completed = { sprint: { ...active, state: 'completed' }, moved_issue_ids: ['issue-id'] }
  const fetchMock = vi.fn<typeof fetch>()
    .mockImplementationOnce(async () => Response.json({ items: [active] }))
    .mockImplementationOnce(async () => Response.json(active))
    .mockImplementationOnce(async () => Response.json(completed))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('planning-token')

  await expect(getProjectSprints('project-id')).resolves.toEqual({ items: [active] })
  await expect(startSprint(active.id)).resolves.toEqual(active)
  await expect(completeSprint(active.id)).resolves.toEqual(completed)
  expect(fetchMock.mock.calls.map(([url, options]) => [
    new URL(String(url)).pathname + new URL(String(url)).search,
    options?.method ?? 'GET',
    options?.body,
    new Headers(options?.headers).get('Authorization'),
  ])).toEqual([
    ['/api/sprints?project=project-id', 'GET', undefined, 'Bearer planning-token'],
    ['/api/sprints/sprint-id/start', 'POST', undefined, 'Bearer planning-token'],
    ['/api/sprints/sprint-id/complete', 'POST', undefined, 'Bearer planning-token'],
  ])
})

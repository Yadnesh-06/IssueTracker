import { afterEach, expect, it, vi } from 'vitest'
import { setAccessToken } from './tokenStore'
import { createProject, listProjects } from './projects'
import { createIssue, getIssue, listIssues, updateIssue } from './issues'

afterEach(() => {
  vi.unstubAllGlobals()
  setAccessToken(null)
})

it('sends authenticated project and issue requests using the service contract', async () => {
  const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({}))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('test-token')

  const project = { key: 'TEAM', name: 'Team' }
  const issue = { project_id: 'project-id', type: 'bug', title: 'A bug', description: 'Reproduction steps', priority: 'low' } as const
  await listProjects(20, 40)
  await createProject(project)
  await listIssues({
    project: 'project-id', status: ['todo', 'done'], priority: ['none', 'high'],
    type: ['bug', 'task'], q: 'A & B', limit: 20, offset: 0,
  })
  await createIssue(issue)
  await getIssue('issue-id')
  await updateIssue('issue-id', { description: 'Updated steps' })

  expect(fetchMock.mock.calls.map(([url, options]) => [
    new URL(String(url)).pathname, options?.method ?? 'GET', options?.body,
  ])).toEqual([
    ['/api/projects', 'GET', undefined],
    ['/api/projects', 'POST', JSON.stringify(project)],
    ['/api/issues', 'GET', undefined],
    ['/api/issues', 'POST', JSON.stringify(issue)],
    ['/api/issues/issue-id', 'GET', undefined],
    ['/api/issues/issue-id', 'PATCH', '{"description":"Updated steps"}'],
  ])
  expect(new URL(String(fetchMock.mock.calls[0][0])).search).toBe('?limit=20&offset=40')
  const issueParams = new URL(String(fetchMock.mock.calls[2][0])).searchParams
  expect([...issueParams]).toEqual([
    ['project', 'project-id'], ['status', 'todo'], ['status', 'done'],
    ['priority', 'none'], ['priority', 'high'], ['type', 'bug'], ['type', 'task'],
    ['q', 'A & B'], ['limit', '20'], ['offset', '0'],
  ])
  for (const [, options] of fetchMock.mock.calls) {
    const headers = new Headers(options?.headers)
    expect(headers.get('Authorization')).toBe('Bearer test-token')
    expect(headers.get('X-Request-ID')).toBeTruthy()
  }
})

it('preserves structured backend errors', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
    code: 'PROJECT_KEY_TAKEN', message: 'A project with this key already exists.',
  }, { status: 409 })))
  await expect(createProject({ key: 'TEAM', name: 'Team' })).rejects.toMatchObject({
    status: 409, code: 'PROJECT_KEY_TAKEN', message: 'A project with this key already exists.',
  })
})

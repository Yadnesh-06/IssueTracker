import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/ApiError'
import { createIssue, getIssue, updateIssue } from '../../api/issues'
import { getProjectMembers } from '../../api/projects'
import { getUsersByIds } from '../../api/users'
import { IssueDetailPage } from './IssueDetailPage'
import { CreateIssuePage, EditIssuePage } from './IssueFormPage'
import { issueFixture } from './issueFixture'

afterEach(cleanup)

vi.mock('../../api/projects', () => ({ getProjectMembers: vi.fn() }))
vi.mock('../../api/users', () => ({ getUsersByIds: vi.fn() }))

const active = { id: 'active-id', username: 'ada', display_name: 'Ada Lovelace' }
const inactive = { id: 'inactive-id', display_name: 'Deleted/Disabled user' }


vi.mock('../../api/issues', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/issues')>(),
  createIssue: vi.fn(),
  getIssue: vi.fn(),
  updateIssue: vi.fn(),
}))

function renderForm(path: string) {
  const client = new QueryClient()
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/projects/:projectId/issues/new" element={<CreateIssuePage />} />
          <Route path="/issues/:issueId/edit" element={<EditIssuePage />} />
          <Route path="/issues/:issueId" element={<IssueDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return client
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(getProjectMembers).mockResolvedValue([active, inactive].map(({ id }) => ({
    id, project_id: 'project-id', user_id: id, role: 'member', added_at: '',
  })))
  vi.mocked(getUsersByIds).mockResolvedValue([active, inactive, { id: 'outsider-id', username: 'outsider' }])
})

it('validates dates, displays structured API validation, and creates an issue with backend defaults', async () => {
  vi.mocked(getIssue).mockResolvedValue(issueFixture)
  vi.mocked(createIssue)
    .mockRejectedValueOnce(new ApiError(422, 'VALIDATION_ERROR', 'Request validation failed', {
      errors: [{ field: 'body.assignee_id', message: 'Assignee is inactive.' }],
    }))
    .mockResolvedValue({ ...issueFixture, number: 21 })
  renderForm('/projects/project-id/issues/new')

  const title = screen.getByLabelText('Title')
  const start = screen.getByLabelText('Start date')
  const due = screen.getByLabelText('Due date')
  const submit = screen.getByRole('button', { name: 'Create issue' })
  fireEvent.change(title, { target: { value: 'Fix login' } })
  fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'bug' } })
  fireEvent.change(start, { target: { value: '2026-11-23' } })
  fireEvent.change(due, { target: { value: '2026-11-21' } })
  fireEvent.click(submit)
  expect(screen.getByRole('alert')).toHaveTextContent('Start date cannot be after due date.')
  expect(due).toHaveFocus()
  expect(createIssue).not.toHaveBeenCalled()

  fireEvent.change(due, { target: { value: '2026-11-24' } })
  const assignee = screen.getByRole('searchbox', { name: 'Assignee' })
  fireEvent.focus(assignee)
  fireEvent.change(assignee, { target: { value: 'LOVELACE' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Ada Lovelace (@ada)' }))
  fireEvent.click(submit)
  expect(await screen.findByRole('alert')).toHaveTextContent('assignee id: Assignee is inactive.')
  expect(title).toHaveValue('Fix login')
  expect(createIssue).toHaveBeenLastCalledWith(expect.objectContaining({ assignee_id: active.id }))
  fireEvent.click(screen.getByRole('button', { name: 'Clear assignee' }))
  fireEvent.click(submit)

  expect(await screen.findByRole('heading', { name: 'Fix login' })).toBeInTheDocument()
  expect(createIssue).toHaveBeenLastCalledWith({
    project_id: 'project-id', title: 'Fix login', type: 'bug', start_date: '2026-11-23', due_date: '2026-11-24',
  })
})

it('populates current fields, sends only changes, and invalidates issue lists after editing', async () => {
  const child = { ...issueFixture, type: 'task' as const, parent_id: 'parent-id', subtasks: [] }
  vi.mocked(getIssue).mockResolvedValue(child)
  vi.mocked(updateIssue)
    .mockRejectedValueOnce(new ApiError(503, 'DEPENDENCY_UNAVAILABLE', 'Could not save changes.'))
    .mockResolvedValue({ ...child, status: 'done', due_date: null })
  const client = renderForm('/issues/issue-id/edit')
  client.setQueryData(['issues', { project: 'project-id' }], { items: [issueFixture] })
  client.setQueryData(['issue', 'parent-id'], issueFixture)

  expect(await screen.findByLabelText('Title')).toHaveValue('Fix login')
  expect(screen.getByLabelText('Description')).toHaveValue('The login page fails.')
  expect(screen.getByLabelText('Labels (one per line)')).toHaveValue('auth')
  expect(screen.queryByLabelText('Parent issue ID')).not.toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'done' } })
  fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save changes.')
  expect(screen.getByLabelText('Status')).toHaveValue('done')
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

  const details = await screen.findByRole('region', { name: 'Details' })
  expect(within(details).getByText('Done')).toBeInTheDocument()
  expect(updateIssue).toHaveBeenCalledTimes(2)
  expect(updateIssue).toHaveBeenLastCalledWith('issue-id', { status: 'done', due_date: null })
  expect(client.getQueryState(['issues', { project: 'project-id' }])?.isInvalidated).toBe(true)
  expect(client.getQueryState(['issue', 'parent-id'])?.isInvalidated).toBe(true)
})

it('returns to the detail without writing when the edit form is unchanged', async () => {
  vi.mocked(getIssue).mockResolvedValue(issueFixture)
  renderForm('/issues/issue-id/edit')
  fireEvent.click(await screen.findByRole('button', { name: 'Save changes' }))
  expect(await screen.findByRole('heading', { name: 'Fix login' })).toBeInTheDocument()
  expect(updateIssue).not.toHaveBeenCalled()
})


it('shows only active project members and searches case-insensitively by username', async () => {
  renderForm('/projects/project-id/issues/new')
  const input = screen.getByRole('searchbox', { name: 'Assignee' })
  fireEvent.focus(input)
  expect(await screen.findByRole('button', { name: 'Ada Lovelace (@ada)' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /outsider|disabled/i })).toBeNull()
  fireEvent.change(input, { target: { value: 'ADA' } })
  expect(screen.getByRole('button', { name: 'Ada Lovelace (@ada)' })).toBeInTheDocument()
  fireEvent.change(input, { target: { value: 'missing' } })
  expect(screen.getByText('No matching project members.')).toBeInTheDocument()
})

it('reports roster lookup failure', async () => {
  vi.mocked(getProjectMembers).mockRejectedValue(new Error('offline'))
  renderForm('/projects/project-id/issues/new')
  fireEvent.focus(screen.getByRole('searchbox', { name: 'Assignee' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load project members.')
})

it('displays an existing assignee and supports clearing it', async () => {
  vi.mocked(getIssue).mockResolvedValue({ ...issueFixture, assignee_id: active.id })
  vi.mocked(updateIssue).mockResolvedValue(issueFixture)
  renderForm('/issues/issue-id/edit')
  const input = await screen.findByRole('searchbox', { name: 'Assignee' })
  await within(input.parentElement!).findByRole('button', { name: 'Clear assignee' })
  await screen.findByDisplayValue('Ada Lovelace (@ada)')
  fireEvent.click(screen.getByRole('button', { name: 'Clear assignee' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
  await screen.findByRole('heading', { name: 'Fix login' })
  expect(updateIssue).toHaveBeenCalledWith('issue-id', { assignee_id: null })
})

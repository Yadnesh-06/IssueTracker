import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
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

function renderForm(path: string, cachedIssue?: typeof issueFixture) {
  const client = new QueryClient()
  if (cachedIssue) client.setQueryData(['issue', cachedIssue.id], cachedIssue)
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

it('validates dates, displays structured API validation, and creates an issue with required fields', async () => {
  vi.mocked(getIssue).mockResolvedValue(issueFixture)
  vi.mocked(createIssue)
    .mockRejectedValueOnce(new ApiError(422, 'VALIDATION_ERROR', 'Request validation failed', {
      errors: [{ field: 'body.assignee_id', message: 'Assignee is inactive.' }],
    }))
    .mockResolvedValue({ ...issueFixture, labels: ['manual-test'], number: 21 })
  renderForm('/projects/project-id/issues/new')

  const title = screen.getByLabelText('Title')
  const start = screen.getByLabelText('Start date')
  const due = screen.getByLabelText('Due date')
  const submit = screen.getByRole('button', { name: 'Create issue' })
  fireEvent.change(title, { target: { value: 'Fix login' } })
  fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'Login fails' } })
  fireEvent.change(screen.getByLabelText('Priority'), { target: { value: 'high' } })
  fireEvent.change(screen.getByLabelText('Parent issue ID'), { target: { value: 'parent-id' } })
  fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'bug' } })
  fireEvent.change(start, { target: { value: '2026-11-23' } })
  fireEvent.change(due, { target: { value: '2026-11-21' } })
  fireEvent.click(submit)
  expect(screen.getByRole('alert')).toHaveTextContent('Start date cannot be after due date.')
  expect(due).toHaveFocus()
  expect(createIssue).not.toHaveBeenCalled()

  fireEvent.change(due, { target: { value: '2026-11-24' } })
  const assignee = screen.getByRole('combobox', { name: 'Assignee' })
  fireEvent.focus(assignee)
  fireEvent.change(assignee, { target: { value: 'LOVELACE' } })
  fireEvent.click(await screen.findByRole('option', { name: 'Ada Lovelace (@ada)' }))
  fireEvent.click(submit)
  expect(await screen.findByRole('alert')).toHaveTextContent('assignee id: Assignee is inactive.')
  expect(title).toHaveValue('Fix login')
  expect(createIssue).toHaveBeenLastCalledWith(expect.objectContaining({ assignee_id: active.id }))
  fireEvent.click(screen.getByRole('button', { name: 'Clear assignee' }))
  fireEvent.change(screen.getByLabelText('Labels (one per line)'), { target: { value: 'manual-test' } })
  vi.mocked(getIssue).mockResolvedValue({ ...issueFixture, labels: ['manual-test'] })
  fireEvent.click(submit)

  expect(await screen.findByRole('heading', { name: 'Fix login' })).toBeInTheDocument()
  expect(screen.getAllByText('manual-test').some((element) => element.tagName === 'LI')).toBe(true)
  expect(createIssue).toHaveBeenLastCalledWith({
    project_id: 'project-id', title: 'Fix login', type: 'bug', description: 'Login fails', priority: 'high', parent_id: 'parent-id', start_date: '2026-11-23', due_date: '2026-11-24', labels: ['manual-test'],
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
  vi.mocked(getIssue).mockResolvedValue({ ...child, status: 'done', due_date: null })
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

it('does not expose a cached edit form while verifying a deleted issue', async () => {
  let rejectLookup!: (error: Error) => void
  vi.mocked(getIssue).mockReturnValueOnce(new Promise((_, reject) => { rejectLookup = reject }))
  renderForm('/issues/issue-id/edit', issueFixture)
  expect(screen.getByRole('status')).toHaveTextContent('Loading issue')
  expect(screen.queryByDisplayValue(issueFixture.title)).toBeNull()
  await act(async () => rejectLookup(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found')))
  expect(await screen.findByRole('alert')).toHaveTextContent('Issue not found')
  expect(screen.queryByDisplayValue(issueFixture.title)).toBeNull()
})


it('shows only active project members and searches case-insensitively by username', async () => {
  renderForm('/projects/project-id/issues/new')
  const input = screen.getByRole('combobox', { name: 'Assignee' })
  fireEvent.focus(input)
  expect(await screen.findByRole('option', { name: 'Ada Lovelace (@ada)' })).toBeInTheDocument()
  expect(screen.queryByRole('option', { name: /outsider|disabled/i })).toBeNull()
  fireEvent.change(input, { target: { value: 'ADA' } })
  expect(screen.getByRole('option', { name: 'Ada Lovelace (@ada)' })).toBeInTheDocument()
  fireEvent.change(input, { target: { value: 'missing' } })
  expect(screen.getByText('No matching project members.')).toBeInTheDocument()
})

it('reports roster lookup failure', async () => {
  vi.mocked(getProjectMembers).mockRejectedValue(new Error('offline'))
  renderForm('/projects/project-id/issues/new')
  fireEvent.focus(screen.getByRole('combobox', { name: 'Assignee' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load project members.')
})

it('displays an existing assignee and supports clearing it', async () => {
  vi.mocked(getIssue).mockResolvedValue({ ...issueFixture, assignee_id: active.id })
  vi.mocked(updateIssue).mockResolvedValue(issueFixture)
  renderForm('/issues/issue-id/edit')
  const input = await screen.findByRole('combobox', { name: 'Assignee' })
  await within(input.parentElement!).findByRole('button', { name: 'Clear assignee' })
  await screen.findByDisplayValue('Ada Lovelace (@ada)')
  fireEvent.click(screen.getByRole('button', { name: 'Clear assignee' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
  await screen.findByRole('heading', { name: 'Fix login' })
  expect(updateIssue).toHaveBeenCalledWith('issue-id', { assignee_id: null })
})


it('requires meaningful title and description, type, and priority before creating', () => {
  renderForm('/projects/project-id/issues/new')
  const submit = screen.getByRole('button', { name: 'Create issue' })
  const title = screen.getByLabelText('Title')
  const description = screen.getByLabelText('Description')
  const type = screen.getByLabelText('Type')
  const priority = screen.getByLabelText('Priority')
  expect(type).toHaveValue('')
  expect(priority).toHaveValue('')
  expect(within(priority).queryByRole('option', { name: 'None' })).toBeNull()
  fireEvent.change(title, { target: { value: '   ' } })
  fireEvent.click(submit)
  expect(title).toHaveAccessibleDescription('Enter a title with 1?200 characters.')
  fireEvent.change(title, { target: { value: 'Valid title' } })
  fireEvent.change(description, { target: { value: '   ' } })
  fireEvent.click(submit)
  expect(description).toHaveAccessibleDescription('Enter a description.')
  fireEvent.change(description, { target: { value: 'Valid description' } })
  fireEvent.click(submit)
  expect(type).toHaveAccessibleDescription('Select an issue type.')
  fireEvent.change(type, { target: { value: 'task' } })
  fireEvent.click(submit)
  expect(priority).toHaveAccessibleDescription('Select a priority.')
  expect(createIssue).not.toHaveBeenCalled()
})

it('allows a status-only change on an issue with legacy values', async () => {
  const legacyIssue = { ...issueFixture, description: null, priority: 'none' as const }
  vi.mocked(getIssue).mockResolvedValue(legacyIssue)
  vi.mocked(updateIssue).mockResolvedValue({ ...legacyIssue, status: 'done' })
  renderForm('/issues/issue-id/edit')
  fireEvent.change(await screen.findByLabelText('Status'), { target: { value: 'done' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
  await screen.findByRole('heading', { name: 'Fix login' })
  expect(updateIssue).toHaveBeenCalledWith('issue-id', { status: 'done' })
})


it('keeps focus on the combobox while navigating its anchored popup', async () => {
  const other = { id: 'other-id', username: 'grace', display_name: 'Grace Hopper' }
  vi.mocked(getProjectMembers).mockResolvedValue([active, other].map(({ id }) => ({
    id, user_id: id, project_id: 'project-id', role: 'member', added_at: '',
  })))
  vi.mocked(getUsersByIds).mockResolvedValue([active, other])
  renderForm('/projects/project-id/issues/new')

  const input = screen.getByRole('combobox', { name: 'Assignee' })
  input.focus()
  const listbox = await screen.findByRole('listbox')
  const [first, second] = within(listbox).getAllByRole('option')
  expect(input.closest('.issue-assignee-anchor')).toContainElement(listbox)
  expect(listbox.closest('.issue-assignee-dropdown')).toBeInTheDocument()
  expect(input).toHaveAttribute('aria-controls', listbox.id)

  fireEvent.keyDown(input, { key: 'ArrowDown' })
  expect(input).toHaveAttribute('aria-activedescendant', first.id)
  fireEvent.keyDown(input, { key: 'ArrowDown' })
  expect(second).toHaveAttribute('aria-selected', 'true')
  fireEvent.keyDown(input, { key: 'ArrowUp' })
  expect(input).toHaveAttribute('aria-activedescendant', first.id)
  fireEvent.keyDown(input, { key: 'Enter' })
  expect(input).toHaveFocus()
  expect(input).toHaveValue('Ada Lovelace (@ada)')
  expect(input).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('listbox')).toBeNull()

  fireEvent.keyDown(input, { key: 'ArrowUp' })
  expect(input).toHaveAttribute('aria-activedescendant', second.id)
  fireEvent.keyDown(input, { key: 'Escape' })
  expect(input).toHaveFocus()
  expect(input).toHaveValue('Ada Lovelace (@ada)')
  expect(screen.queryByRole('listbox')).toBeNull()

  fireEvent.click(input)
  expect(await screen.findByRole('listbox')).toBeInTheDocument()
  fireEvent.pointerDown(screen.getByRole('heading', { name: 'Create issue' }))
  expect(screen.queryByRole('listbox')).toBeNull()
})

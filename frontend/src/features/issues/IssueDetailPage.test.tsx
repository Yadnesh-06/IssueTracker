import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createIssue, createIssueLink, deleteIssue, deleteIssueLink, getIssue, getProjectIssues, listIssues, updateIssue } from '../../api/issues'
import { ApiError } from '../../api/ApiError'
import { getIssueWatchers, getNotifications, getUnreadCount, unwatchIssue, watchIssue } from '../../api/notifications'
import { AuthContext, type AuthContextValue } from '../../auth/authContextValue'
import { ProtectedRoute } from '../../auth/ProtectedRoute'
import { NotificationBell } from '../../components/NotificationBell'
import { issueFixture } from './issueFixture'
import type { IssueDetail } from '../../api/issues'
import { IssueDetailPage } from './IssueDetailPage'
import { IssueListPage } from './IssueListPage'

vi.mock('../../api/issues', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/issues')>(),
  createIssue: vi.fn(),
  createIssueLink: vi.fn(),
  deleteIssue: vi.fn(),
  deleteIssueLink: vi.fn(),
  getIssue: vi.fn(),
  getProjectIssues: vi.fn(),
  listIssues: vi.fn(),
  updateIssue: vi.fn(),
}))
vi.mock('../../hooks/useUsers', () => ({ useUsers: () => ({ data: [] }) }))
vi.mock('../../api/notifications', () => ({
  getIssueWatchers: vi.fn(),
  getNotifications: vi.fn(),
  getUnreadCount: vi.fn(),
  markNotificationRead: vi.fn(),
  unwatchIssue: vi.fn(),
  watchIssue: vi.fn(),
}))
vi.mock('../projects/useAssigneeNames', () => ({
  useAssigneeNames: () => ({ nameOf: () => null }),
}))
vi.mock('./ActivityTimeline', () => ({ ActivityTimeline: () => null }))

const issue: IssueDetail = {
  id: 'issue-1',
  project_id: 'project-1',
  key: 'DEMO-1',
  type: 'story',
  title: 'Estimate the work',
  status: 'todo',
  priority: 'none',
  assignee_id: null,
  reporter_id: 'user-1',
  parent_id: null,
  parent_key: null,
  sprint_id: null,
  labels: [],
  story_points: null,
  due_date: null,
  rank: 'a0',
  updated_at: '2026-01-01T00:00:00Z',
  description: null,
  start_date: null,
  created_at: '2026-01-01T00:00:00Z',
  subtasks: [],
  issue_links: [],
}

function renderIssueDetails(issueId = 'issue-1', cachedIssue?: IssueDetail) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  if (cachedIssue) queryClient.setQueryData(['issue', issueId], cachedIssue)
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/issues/${issueId}`]}>
        <Routes>
          <Route path="/issues/:issueId" element={<IssueDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(cleanup)

describe('IssueDetailPage advanced fields', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssue).mockResolvedValue(issue)
    vi.mocked(getProjectIssues).mockResolvedValue([])
    vi.mocked(updateIssue).mockResolvedValue({ ...issue, story_points: 0 })
  })

  it('allows setting story points to zero', async () => {
    renderIssueDetails()

    const input = await screen.findByLabelText('Story points')
    expect(input).toHaveAttribute('min', '0')
    fireEvent.change(input, { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(updateIssue).toHaveBeenCalledWith('issue-1', expect.objectContaining({
        story_points: 0,
      }))
    })
  })

  it('allows equal start and due dates, including leap day', async () => {
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '2024-02-29' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2024-02-29' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(updateIssue).toHaveBeenCalledWith('issue-1', expect.objectContaining({
        start_date: '2024-02-29',
        due_date: '2024-02-29',
      }))
    })
  })

  it('clears one date while preserving the other', async () => {
    vi.mocked(getIssue).mockResolvedValue({
      ...issue,
      start_date: '2026-03-01',
      due_date: '2026-03-14',
    })
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(updateIssue).toHaveBeenCalledWith('issue-1', expect.objectContaining({
        start_date: null,
        due_date: '2026-03-14',
      }))
    })
  })

  it('rejects a start date after the due date before calling the API', async () => {
    renderIssueDetails()

    const startDate = await screen.findByLabelText('Start date')
    fireEvent.change(startDate, { target: { value: '2026-03-15' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-03-14' } })
    fireEvent.submit(startDate.closest('form')!)

    expect(await screen.findByRole('alert')).toHaveTextContent('Start date cannot be after due date.')
    expect(updateIssue).not.toHaveBeenCalled()
  })
})

it('loads and renders the issue details and linked subtasks', async () => {
  vi.mocked(getIssue).mockResolvedValue(issueFixture)
  vi.mocked(getProjectIssues).mockResolvedValue([])
  renderIssueDetails('issue-id')
  expect(screen.getByRole('status')).toHaveTextContent('Loading issue')
  expect(await screen.findByRole('heading', { name: 'Fix login' })).toBeInTheDocument()
  expect(screen.getByText('The login page fails.')).toBeInTheDocument()
  expect(screen.getByText('reporter-id')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'TEAM-22 Check logs' })).toHaveAttribute('href', '/issues/child-id')
  expect(screen.getByRole('link', { name: 'Project TEAM' })).toHaveAttribute('href', '/issues?project=project-id')
})

it('adds a related issue, renders the link on either issue after reloading, and removes it', async () => {
  const related = { ...issue, id: 'issue-2', key: 'DEMO-2', title: 'Follow-up issue' }
  const linkTo = (target: IssueDetail) => ({
    linked_issue_id: target.id,
    linked_issue_key: target.key,
    linked_issue_title: target.title,
    link_type: 'relates_to' as const,
  })
  let linked = false
  vi.mocked(getProjectIssues).mockResolvedValue([issue, related])
  vi.mocked(getIssue).mockImplementation(async (id) => {
    const [current, target] = id === issue.id ? [issue, related] : [related, issue]
    return { ...current, issue_links: linked ? [linkTo(target)] : [] }
  })
  vi.mocked(createIssueLink).mockImplementationOnce(async () => {
    linked = true
    return { ...issue, issue_links: [linkTo(related)] }
  })
  vi.mocked(deleteIssueLink).mockImplementationOnce(async () => { linked = false })
  vi.mocked(createIssueLink).mockClear()
  vi.mocked(deleteIssue).mockClear()

  const firstVisit = renderIssueDetails(issue.id)
  const picker = await screen.findByLabelText('Select issue')
  await within(picker).findByRole('option', { name: /Follow-up issue/ })
  expect(within(picker).queryByRole('option', { name: /Estimate the work/ })).toBeNull()
  expect(screen.queryByLabelText('Relationship')).toBeNull()
  fireEvent.change(picker, { target: { value: related.id } })
  fireEvent.click(screen.getByRole('button', { name: 'Add related issue' }))
  expect(await screen.findByRole('link', { name: related.key })).toHaveAttribute('href', '/issues/issue-2')
  expect(createIssueLink).toHaveBeenCalledExactlyOnceWith(issue.id, related.id)
  expect(within(picker).queryByRole('option', { name: /Follow-up issue/ })).toBeNull()
  firstVisit.unmount()

  const refreshedVisit = renderIssueDetails(issue.id)
  expect(await screen.findByRole('link', { name: related.key })).toBeInTheDocument()
  refreshedVisit.unmount()

  const reverseVisit = renderIssueDetails(related.id)
  expect(await screen.findByRole('link', { name: issue.key })).toHaveAttribute('href', '/issues/issue-1')
  fireEvent.click(screen.getByRole('button', { name: 'Remove link' }))
  expect(await screen.findByText('No related issues.')).toBeInTheDocument()
  expect(deleteIssueLink).toHaveBeenCalledWith(related.id, issue.id)
  expect(deleteIssue).not.toHaveBeenCalled()
  expect(screen.getByRole('heading', { name: related.title })).toBeInTheDocument()
  reverseVisit.unmount()

  renderIssueDetails(issue.id)
  expect(await screen.findByRole('heading', { name: issue.title })).toBeInTheDocument()
  expect(screen.getByText('No related issues.')).toBeInTheDocument()
})

it('renders the not-found state for a missing issue', async () => {
  vi.mocked(getIssue).mockRejectedValue(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
  vi.mocked(getProjectIssues).mockResolvedValue([])
  renderIssueDetails('issue-id')
  expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
})

it('shows other API failures with a retry button', async () => {
  vi.mocked(getIssue).mockRejectedValue(new ApiError(403, 'FORBIDDEN', 'Issue access denied'))
  vi.mocked(getProjectIssues).mockResolvedValue([])
  renderIssueDetails('issue-id')
  expect(await screen.findByRole('alert')).toHaveTextContent('Issue access denied')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
})


it('hides previously loaded details when the API denies access', async () => {
  vi.mocked(getIssue).mockRejectedValueOnce(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
  renderIssueDetails(issue.id, issue)

  expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
  expect(screen.queryByText(issue.title)).toBeNull()
  expect(screen.queryByRole('button', { name: 'Save changes' })).toBeNull()
})

it('does not expose cached details while a fresh issue lookup is pending', async () => {
  let rejectLookup!: (error: Error) => void
  vi.mocked(getIssue).mockReturnValueOnce(new Promise((_, reject) => { rejectLookup = reject }))
  renderIssueDetails(issue.id, issue)

  expect(screen.getByRole('status')).toHaveTextContent('Loading issue')
  expect(screen.queryByText(issue.title)).toBeNull()
  await act(async () => rejectLookup(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found')))
  expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
  expect(screen.queryByText(issue.title)).toBeNull()
})

const auth: AuthContextValue = {
  user: { id: 'user-1', username: 'reporter', email: null, display_name: null, status: 'active', created_at: '' },
  isAuthenticated: true,
  isLoading: false,
  login: vi.fn(),
  updateUser: vi.fn<AuthContextValue['updateUser']>(),
  logout: vi.fn(),
}

describe('issue watching', () => {
  function renderWatching(initialPath = `/issues/${issue.id}`) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={auth}>
          <MemoryRouter initialEntries={[initialPath]}>
            <NotificationBell />
            <Routes>
              <Route element={<ProtectedRoute />}>
                <Route path="/issues" element={<h1>Issues</h1>} />
                <Route path="/issues/:issueId" element={<IssueDetailPage />} />
              </Route>
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    return client
  }

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssue).mockResolvedValue(issue)
    vi.mocked(getProjectIssues).mockResolvedValue([])
    vi.mocked(getUnreadCount).mockResolvedValue({ unread_count: 1 })
    vi.mocked(getNotifications).mockResolvedValue([{
      id: 'notification-1', recipient_id: 'user-1', type: 'comment', issue_id: issue.id, issue_key: issue.key,
      actor_id: 'other', created_at: issue.created_at, read_at: null, data: {},
    }])
    vi.mocked(getIssueWatchers).mockResolvedValue({ watcher_ids: [], watching: false })
  })

  it('waits for accessible issue details and displays the subscription returned by the API', async () => {
    let resolveIssue!: (value: IssueDetail) => void
    vi.mocked(getIssue).mockReturnValueOnce(new Promise((resolve) => { resolveIssue = resolve }))
    vi.mocked(getIssueWatchers).mockResolvedValue({ watcher_ids: ['user-1'], watching: true })
    renderWatching()
    expect(getIssueWatchers).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: /watch issue/i })).toBeNull()
    await act(async () => resolveIssue(issue))
    expect(await screen.findByRole('button', { name: 'Unwatch issue' })).toBeInTheDocument()
    expect(getIssueWatchers).toHaveBeenCalledWith(issue.id)
  })

  it('synchronizes Watch and Unwatch between the details header and notification bell', async () => {
    let watching = false
    vi.mocked(getIssueWatchers).mockImplementation(async () => ({
      watcher_ids: watching ? ['user-1'] : [], watching,
    }))
    vi.mocked(watchIssue).mockImplementationOnce(async () => { watching = true })
    vi.mocked(unwatchIssue).mockImplementationOnce(async () => { watching = false })
    renderWatching()
    const header = within((await screen.findByRole('heading', { name: issue.title })).closest('.work-heading') as HTMLElement)
    fireEvent.click(screen.getByRole('button', { name: 'Notifications' }))
    const notification = within(await screen.findByRole('article'))
    await notification.findByRole('button', { name: 'Watch issue' })
    fireEvent.click(await header.findByRole('button', { name: 'Watch issue' }))
    expect(await notification.findByRole('button', { name: 'Unwatch issue' })).toBeInTheDocument()
    expect(header.getByRole('button', { name: 'Unwatch issue' })).toBeInTheDocument()
    expect(watchIssue).toHaveBeenCalledExactlyOnceWith(issue.id)
    fireEvent.click(notification.getByRole('button', { name: 'Unwatch issue' }))
    expect(await header.findByRole('button', { name: 'Watch issue' })).toBeInTheDocument()
    expect(notification.getByRole('button', { name: 'Watch issue' })).toBeInTheDocument()
    expect(unwatchIssue).toHaveBeenCalledExactlyOnceWith(issue.id)
  })

  it('shows watcher loading and errors without hiding the issue', async () => {
    let rejectWatchers!: (error: Error) => void
    vi.mocked(getIssueWatchers).mockReturnValueOnce(new Promise((_, reject) => { rejectWatchers = reject }))
    renderWatching()
    expect(await screen.findByText('Loading watch status...')).toBeInTheDocument()
    await act(async () => rejectWatchers(new Error('Unavailable')))
    expect(await screen.findByText('Unable to load watch status')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: issue.title })).toBeInTheDocument()
  })

  it('does not request watchers for inaccessible issues', async () => {
    vi.mocked(getIssue).mockRejectedValueOnce(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
    renderWatching()
    expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
    expect(getIssueWatchers).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: /watch issue/i })).toBeNull()
  })

  it('opens the protected Issue Details route from a notification and handles lost access', async () => {
    vi.mocked(getIssue).mockRejectedValueOnce(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
    renderWatching('/issues')
    fireEvent.click(screen.getByRole('button', { name: 'Notifications' }))
    fireEvent.click(await screen.findByRole('link', { name: /DEMO-1 A new comment was added/ }))
    expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
    expect(getIssue).toHaveBeenCalledWith(issue.id, expect.any(AbortSignal))
    expect(screen.queryByRole('heading', { name: issue.title })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Notifications' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('removes the control when reloading issue details detects revoked access', async () => {
    const client = renderWatching()
    expect(await screen.findByRole('button', { name: 'Watch issue' })).toBeInTheDocument()
    vi.mocked(getIssue).mockRejectedValueOnce(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
    await act(async () => { await client.invalidateQueries({ queryKey: ['issue', issue.id] }) })
    expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /watch issue/i })).toBeNull()
  })

  it('removes both watch buttons when a mutation detects revoked access', async () => {
    renderWatching()
    fireEvent.click(screen.getByRole('button', { name: 'Notifications' }))
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Watch issue' })).toHaveLength(2))
    const denied = new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found')
    vi.mocked(watchIssue).mockRejectedValueOnce(denied)
    vi.mocked(getIssueWatchers).mockRejectedValue(denied)
    fireEvent.click(screen.getAllByRole('button', { name: 'Watch issue' })[0])
    await waitFor(() => expect(screen.getAllByText('Unable to load watch status')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /watch issue/i })).toBeNull()
  })
})

describe('issue deletion', () => {

  function CurrentLocation() {
    const location = useLocation()
    return <p>Destination: {location.pathname}{location.search}</p>
  }

  function renderDeletion(user = auth.user) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } })
    client.setQueryData(['issues', { project: issue.project_id }], { items: [issue] })
    client.setQueryData(['issues', { project: issue.project_id, sprint: 'none' }], [issue])
    client.setQueryData(['issues', { project: issue.project_id, sprint: 'active' }], [issue])
    client.setQueryData(['issue', 'linked-issue'], issue)
    client.setQueryData(['project-status-board', issue.project_id], [issue])
    render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={{ ...auth, user }}>
          <MemoryRouter initialEntries={[`/issues/${issue.id}`]}>
            <Routes>
              <Route path="/issues/:issueId" element={<IssueDetailPage />} />
              <Route path="/issues" element={<CurrentLocation />} />
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    return client
  }

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssue).mockResolvedValue(issue)
    vi.mocked(getProjectIssues).mockResolvedValue([])
    vi.mocked(deleteIssue).mockResolvedValue(undefined)
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
      configurable: true,
      value(this: HTMLDialogElement) { this.open = true },
    })
    Object.defineProperty(HTMLDialogElement.prototype, 'close', {
      configurable: true,
      value(this: HTMLDialogElement) { this.open = false },
    })
  })

  afterEach(() => {
    Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
    Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
  })

  it('only shows the action to the reporter', async () => {
    renderDeletion({ ...auth.user!, id: 'another-user' })
    await screen.findByRole('heading', { name: issue.title })
    expect(screen.queryByRole('button', { name: 'Delete Issue' })).toBeNull()
    cleanup()
    renderDeletion()
    expect(await screen.findByRole('button', { name: 'Delete Issue' })).toBeInTheDocument()
  })

  it('confirms the key and permanent deletion, and cancel preserves the issue', async () => {
    renderDeletion()
    const trigger = await screen.findByRole('button', { name: 'Delete Issue' })
    fireEvent.click(trigger)
    const dialog = screen.getByRole('dialog', { name: 'Delete Issue' })
    expect(dialog).toHaveAccessibleDescription(/Permanently delete DEMO-1/)
    expect(within(dialog).getByText(/comments, worklogs, activity history/)).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(trigger).toHaveFocus()
    expect(screen.getByRole('heading', { name: issue.title })).toBeInTheDocument()
    expect(deleteIssue).not.toHaveBeenCalled()
  })

  it('prevents duplicate submissions and clears issue and planning caches on success', async () => {
    let resolveDeletion!: () => void
    vi.mocked(deleteIssue).mockReturnValueOnce(new Promise((resolve) => { resolveDeletion = resolve }))
    const client = renderDeletion()
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Issue' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete Issue' })
    const form = within(dialog).getByRole('button', { name: 'Delete Issue' }).closest('form')!
    fireEvent.submit(form)
    fireEvent.submit(form)
    await waitFor(() => expect(deleteIssue).toHaveBeenCalledTimes(1))
    expect(within(dialog).getByRole('button', { name: 'Deleting…' })).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled()
    await act(async () => resolveDeletion())
    expect(await screen.findByText('Destination: /issues?project=project-1')).toBeInTheDocument()
    expect(deleteIssue).toHaveBeenCalledWith(issue.id)
    expect(client.getQueryData(['issue', issue.id])).toBeUndefined()
    expect(client.getQueryData(['issues', { project: issue.project_id }])).toBeUndefined()
    expect(client.getQueryData(['issues', { project: issue.project_id, sprint: 'none' }])).toBeUndefined()
    expect(client.getQueryData(['issues', { project: issue.project_id, sprint: 'active' }])).toBeUndefined()
    expect(client.getQueryState(['issue', 'linked-issue'])?.isInvalidated).toBe(true)
    expect(client.getQueryState(['project-status-board', issue.project_id])?.isInvalidated).toBe(true)
  })

  it('reloads the project issue list without the deleted issue', async () => {
    vi.mocked(listIssues).mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 60_000 } } })
    client.setQueryData(['issues', {
      project: issue.project_id, status: [], priority: [], type: [], q: '', limit: 20, offset: 0,
    }], { items: [issue], total: 1, limit: 20, offset: 0 })
    render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={auth}>
          <MemoryRouter initialEntries={[`/issues/${issue.id}`]}>
            <Routes>
              <Route path="/issues/:issueId" element={<IssueDetailPage />} />
              <Route path="/issues" element={<IssueListPage />} />
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Issue' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete Issue' }))
    expect(await screen.findByRole('heading', { name: 'No issues found.' })).toBeInTheDocument()
    expect(screen.queryByText(issue.title)).toBeNull()
    expect(listIssues).toHaveBeenCalledWith(expect.objectContaining({ project: issue.project_id }), expect.any(AbortSignal))
  })

  it.each([
    [new ApiError(403, 'NOT_REPORTER', 'Forbidden'), 'Only the issue reporter can delete this issue.'],
    [new ApiError(409, 'HAS_SUBTASKS', 'Conflict'), 'Issues with subtasks cannot be deleted.'],
    [new Error('Network failed'), 'Unable to delete the issue. Please try again.'],
  ])('shows a useful error when deletion fails', async (error, message) => {
    vi.mocked(deleteIssue).mockRejectedValueOnce(error)
    renderDeletion()
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Issue' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete Issue' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete Issue' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(message)
    expect(screen.getByRole('heading', { name: issue.title })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Delete Issue' })).toBeEnabled()
  })
})


it('keeps inline subtask creation on the parent with the required fields', async () => {
  vi.mocked(getIssue).mockResolvedValue(issue)
  vi.mocked(getProjectIssues).mockResolvedValue([])
  vi.mocked(createIssue).mockResolvedValue({ ...issueFixture, number: 2, parent_id: issue.id })
  renderIssueDetails()

  fireEvent.click(await screen.findByRole('button', { name: 'Add subtask' }))
  expect(screen.getByLabelText('Type')).toHaveValue('')
  expect(screen.getByLabelText('Priority')).toHaveValue('')
  fireEvent.change(screen.getByLabelText('Summary'), { target: { value: 'Test the fix' } })
  fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'Check the result' } })
  fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'task' } })
  fireEvent.change(screen.getByLabelText('Priority'), { target: { value: 'medium' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create subtask' }))
  await waitFor(() => expect(createIssue).toHaveBeenCalledWith({
    project_id: issue.project_id,
    parent_id: issue.id,
    title: 'Test the fix',
    description: 'Check the result',
    type: 'task',
    priority: 'medium',
    assignee_id: null,
  }))
})

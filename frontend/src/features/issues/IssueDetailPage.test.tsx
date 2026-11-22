import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createIssue, getIssue, getProjectIssues, updateIssue } from '../../api/issues'
import { ApiError } from '../../api/ApiError'
import { issueFixture } from './issueFixture'
import type { IssueDetail } from '../../api/issues'
import { IssueDetailPage } from './IssueDetailPage'

vi.mock('../../api/issues', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/issues')>(),
  createIssue: vi.fn(),
  createIssueLink: vi.fn(),
  deleteIssueLink: vi.fn(),
  getIssue: vi.fn(),
  getProjectIssues: vi.fn(),
  updateIssue: vi.fn(),
}))
vi.mock('../../hooks/useUsers', () => ({ useUsers: () => ({ data: [] }) }))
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

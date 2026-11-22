import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getIssueDetails, updateIssueDates, updateIssueStoryPoints } from '../../api/issues'
import type { IssueDetail } from '../../api/issues'
import { IssueDetailPage } from './IssueDetailPage'

vi.mock('../../api/issues', () => ({
  createIssue: vi.fn(),
  getIssueDetails: vi.fn(),
  updateIssueDates: vi.fn(),
  updateIssueStoryPoints: vi.fn(),
}))
vi.mock('../../components/NotificationBell', () => ({ NotificationBell: () => null }))
vi.mock('../../hooks/useUsers', () => ({ useUsers: () => ({ data: [] }) }))
vi.mock('../projects/useAssigneeNames', () => ({ useAssigneeNames: () => ({ nameOf: () => null }) }))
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
}

function renderIssueDetails() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/issues/issue-1']}>
        <Routes>
          <Route path="/issues/:issueId" element={<IssueDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('IssueDetailPage story points', () => {
  afterEach(() => cleanup())

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssueDetails).mockResolvedValue(issue)
    vi.mocked(updateIssueDates).mockImplementation(async (_issueId, dates) => ({ ...issue, ...dates }))
    vi.mocked(updateIssueStoryPoints).mockResolvedValue({ ...issue, story_points: 0 })
  })

  it('allows setting an issue estimate to zero', async () => {
    renderIssueDetails()

    const input = await screen.findByLabelText('Story points')
    expect(input).toHaveAttribute('min', '0')
    fireEvent.change(input, { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save estimate' }))

    await waitFor(() => {
      expect(updateIssueStoryPoints).toHaveBeenCalledWith('issue-1', 0)
    })
  })

  it('saves both issue dates together', async () => {
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '2026-03-01' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-03-14' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save dates' }))

    await waitFor(() => {
      expect(updateIssueDates).toHaveBeenCalledWith('issue-1', {
        start_date: '2026-03-01',
        due_date: '2026-03-14',
      })
    })
  })

  it('allows equal dates including leap day', async () => {
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '2024-02-29' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2024-02-29' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save dates' }))

    await waitFor(() => {
      expect(updateIssueDates).toHaveBeenCalledWith('issue-1', {
        start_date: '2024-02-29',
        due_date: '2024-02-29',
      })
    })
  })

  it('clears one date without clearing the other', async () => {
    vi.mocked(getIssueDetails).mockResolvedValue({
      ...issue,
      start_date: '2026-03-01',
      due_date: '2026-03-14',
    })
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save dates' }))

    await waitFor(() => {
      expect(updateIssueDates).toHaveBeenCalledWith('issue-1', {
        start_date: null,
        due_date: '2026-03-14',
      })
    })
  })

  it('rejects a start date after the due date before saving', async () => {
    renderIssueDetails()

    fireEvent.change(await screen.findByLabelText('Start date'), { target: { value: '2026-03-15' } })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-03-14' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save dates' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Start date cannot be after the due date.')
    expect(updateIssueDates).not.toHaveBeenCalled()
  })
})

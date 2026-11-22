import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  createIssueComment,
  deleteIssueComment,
  getIssueActivity,
  updateIssueComment,
  type ActivityEntry,
} from '../../api/activity'
import { ActivityTimeline } from './ActivityTimeline'

vi.mock('../../api/activity', () => ({
  createIssueComment: vi.fn(),
  deleteIssueComment: vi.fn(),
  getIssueActivity: vi.fn(),
  updateIssueComment: vi.fn(),
}))

vi.mock('../../auth/useAuth', () => ({
  useAuth: () => ({ user: { id: 'user-a' } }),
}))

const historyEntry: ActivityEntry = {
  id: 'history-1',
  issue_id: 'issue-1',
  type: 'status_changed',
  actor_id: 'user-b',
  body: null,
  data: { from: 'To Do', to: 'In Progress' },
  created_at: '2026-11-22T10:00:00Z',
  edited_at: null,
}

const ownComment: ActivityEntry = {
  id: 'comment-own',
  issue_id: 'issue-1',
  type: 'comment',
  actor_id: 'user-a',
  body: '**Looks good**',
  data: {},
  created_at: '2026-11-22T11:00:00Z',
  edited_at: null,
}

const otherComment: ActivityEntry = {
  ...ownComment,
  id: 'comment-other',
  actor_id: 'user-b',
  body: 'A teammate comment',
}

function renderTimeline() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ActivityTimeline issueId="issue-1" />
    </QueryClientProvider>,
  )
}

describe('ActivityTimeline', () => {
  afterEach(() => cleanup())

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssueActivity).mockResolvedValue({
      items: [historyEntry, ownComment, otherComment],
      next_cursor: null,
    })
    vi.mocked(createIssueComment).mockResolvedValue(ownComment)
    vi.mocked(updateIssueComment).mockResolvedValue({ ...ownComment, body: 'Updated' })
    vi.mocked(deleteIssueComment).mockResolvedValue(undefined)
  })

  it('shows comment and history entries, and limits actions to the author', async () => {
    renderTimeline()

    expect(await screen.findByText('changed status from To Do to In Progress')).toBeInTheDocument()
    expect(screen.getByText('Looks good', { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText('A teammate comment')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(1)
    expect(screen.getAllByRole('button', { name: 'Delete' })).toHaveLength(1)
  })

  it('shows previous and new values for issue date changes', async () => {
    vi.mocked(getIssueActivity).mockResolvedValueOnce({
      items: [{
        ...historyEntry,
        type: 'start_date_changed',
        data: { from: null, to: '2026-03-01' },
      }],
      next_cursor: null,
    })
    renderTimeline()

    expect(await screen.findByText('changed the start date from None to 2026-03-01')).toBeInTheDocument()
  })

  it('creates and edits comments', async () => {
    renderTimeline()
    const textarea = await screen.findByLabelText('Add a comment')
    fireEvent.change(textarea, { target: { value: 'New **comment**' } })
    fireEvent.click(screen.getByRole('button', { name: 'Comment' }))
    await waitFor(() => expect(createIssueComment).toHaveBeenCalledWith('issue-1', 'New **comment**'))

    fireEvent.click(screen.getAllByRole('button', { name: 'Edit' })[0])
    const editArea = screen.getByLabelText('Edit comment')
    fireEvent.change(editArea, { target: { value: 'Edited comment' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save comment' }))
    await waitFor(() => expect(updateIssueComment).toHaveBeenCalledWith('comment-own', 'Edited comment'))
  })

  it('deletes an authored comment', async () => {
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: 'next-page' })
      .mockResolvedValue({ items: [historyEntry], next_cursor: null })
    renderTimeline()

    await screen.findByText('Looks good', { selector: 'strong' })
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(deleteIssueComment).toHaveBeenCalledWith('comment-own'))
  })

  it('loads older activity using the cursor returned by the API', async () => {
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: 'next-page' })
      .mockResolvedValueOnce({ items: [historyEntry], next_cursor: null })
    renderTimeline()

    await screen.findByText('Looks good', { selector: 'strong' })
    fireEvent.click(screen.getByRole('button', { name: 'Load older activity' }))
    await waitFor(() => expect(getIssueActivity).toHaveBeenCalledWith('issue-1', 'next-page'))
    expect(await screen.findByText('changed status from To Do to In Progress')).toBeInTheDocument()
  })
})

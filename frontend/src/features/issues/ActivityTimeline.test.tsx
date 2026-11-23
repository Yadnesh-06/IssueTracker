import { focusManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  createIssueComment,
  deleteIssueComment,
  getIssueActivity,
  getIssueParticipants,
  updateIssueComment,
  type ActivityEntry,
} from '../../api/activity'
import { getUsersByIds, searchUsers, type UserSummary } from '../../api/users'
import { ApiError } from '../../api/ApiError'
import { ActivityTimeline } from './ActivityTimeline'

vi.mock('../../api/activity', () => ({
  createIssueComment: vi.fn(),
  deleteIssueComment: vi.fn(),
  getIssueActivity: vi.fn(),
  getIssueParticipants: vi.fn(),
  updateIssueComment: vi.fn(),
}))

vi.mock('../../api/users', () => ({ getUsersByIds: vi.fn(), searchUsers: vi.fn() }))

const { currentUser } = vi.hoisted(() => ({
  currentUser: {
    id: 'user-a',
    display_name: 'Ada Lovelace',
    username: 'ada',
    status: 'active',
    profile_picture_url: null as string | null,
  },
}))

vi.mock('../../auth/useAuth', () => ({
  useAuth: () => ({ user: currentUser }),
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

const worklogEntry: ActivityEntry = {
  ...historyEntry,
  id: 'worklog-1',
  type: 'worklog',
  data: { minutes: 15 },
}

const users: UserSummary[] = [
  { id: 'user-a', display_name: 'Ada Lovelace', username: 'ada' },
  { id: 'user-b', username: 'grace', profile_picture_url: 'https://images.example/grace.png' },
  { id: 'user-c', username: 'alan' },
]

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

async function advance(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

describe('ActivityTimeline', () => {
  afterEach(() => {
    cleanup()
    focusManager.setFocused(undefined)
    vi.useRealTimers()
  })

  beforeEach(() => {
    vi.resetAllMocks()
    currentUser.profile_picture_url = null
    vi.mocked(getIssueActivity).mockResolvedValue({
      items: [worklogEntry, otherComment, ownComment, historyEntry],
      next_cursor: null,
    })
    vi.mocked(getIssueParticipants).mockResolvedValue({ participants: ['user-a', 'user-c'] })
    vi.mocked(getUsersByIds).mockImplementation(async (ids) =>
      users.filter((user) => ids.includes(user.id)),
    )
    vi.mocked(searchUsers).mockResolvedValue([{ id: 'user-c', username: 'alan', display_name: 'Alan', profile_picture_url: 'https://images.example/alan.png' }])
    vi.mocked(createIssueComment).mockResolvedValue(ownComment)
    vi.mocked(updateIssueComment).mockResolvedValue({ ...ownComment, body: 'Updated' })
    vi.mocked(deleteIssueComment).mockResolvedValue(undefined)
  })

  it('shows comment and history entries, and limits actions to the author', async () => {
    renderTimeline()

    expect(await screen.findByText('changed status from To Do to In Progress')).toBeInTheDocument()
    expect(screen.getByText('Looks good', { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText('A teammate comment')).toBeInTheDocument()
    const [history, owner, other, worklog] = screen.getAllByRole('article').map((entry) => within(entry))
    expect(await history.findByText('grace')).toBeInTheDocument()
    expect(history.getByAltText('')).toHaveAttribute('src', 'https://images.example/grace.png')
    expect(owner.getByText('Ada Lovelace')).toBeInTheDocument()
    expect(owner.getByText('AL')).toBeInTheDocument()
    expect(owner.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
    expect(owner.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
    expect(other.getByText('grace')).toBeInTheDocument()
    expect(other.getByAltText('')).toHaveAttribute('src', 'https://images.example/grace.png')
    expect(other.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
    expect(other.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument()
    expect(worklog.getByText('grace')).toBeInTheDocument()
    expect(worklog.getByText('logged 15 minutes')).toBeInTheDocument()

    const participants = within(screen.getByRole('region', { name: 'Issue participants' }))
    expect(participants.getByText('Ada Lovelace')).toBeInTheDocument()
    expect(participants.getByText('alan')).toBeInTheDocument()
    expect(participants.queryByText('grace')).not.toBeInTheDocument()
    expect(getUsersByIds).toHaveBeenCalledExactlyOnceWith(['user-a', 'user-b', 'user-c'], expect.any(AbortSignal))
  })

  it('uses the current user avatar when available and falls back to initials on error', async () => {
    currentUser.profile_picture_url = '/profile/ada.png'
    renderTimeline()
    const owner = within((await screen.findAllByRole('article'))[1])
    const avatar = owner.getByAltText('')
    expect(avatar).toHaveAttribute('src', '/profile/ada.png')
    fireEvent.error(avatar)
    expect(owner.getByText('AL')).toBeInTheDocument()
  })

  it('refreshes other users avatars while the activity timeline stays open', async () => {
    vi.useFakeTimers()
    vi.mocked(getUsersByIds)
      .mockImplementationOnce(async (ids) => users
        .filter((identity) => ids.includes(identity.id))
        .map(({ profile_picture_url: _picture, ...identity }) => identity))
      .mockImplementation(async (ids) => users.filter((identity) => ids.includes(identity.id)))
    renderTimeline()
    await advance(50)
    expect(within(screen.getAllByRole('article')[0]).queryByAltText('')).not.toBeInTheDocument()

    await advance(60_000)

    const history = within(screen.getAllByRole('article')[0])
    expect(getUsersByIds).toHaveBeenCalledTimes(2)
    expect(history.getByAltText('')).toHaveAttribute('src', 'https://images.example/grace.png')
  })

  it('preserves masked labels and keeps entries for missing users visible', async () => {
    vi.mocked(getIssueActivity).mockResolvedValue({
      items: [
        { ...otherComment, actor_id: 'deleted-user' },
        { ...historyEntry, actor_id: 'disabled-user' },
        { ...worklogEntry, actor_id: 'missing-user' },
      ],
      next_cursor: null,
    })
    vi.mocked(getIssueParticipants).mockResolvedValue({ participants: ['missing-user'] })
    vi.mocked(getUsersByIds).mockResolvedValue([
      { id: 'deleted-user', display_name: 'Deleted/Disabled user' },
      { id: 'disabled-user', display_name: 'Deleted/Disabled user' },
    ])
    renderTimeline()
    expect(await screen.findAllByText('Deleted/Disabled user')).toHaveLength(2)
    expect(screen.getAllByText('Unavailable user')).toHaveLength(2)
    expect(screen.getByText('A teammate comment')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
  })

  it('keeps activity and participant chips available when identity lookup fails', async () => {
    vi.mocked(getUsersByIds).mockRejectedValue(new Error('Lookup failed'))
    renderTimeline()
    const participants = within(screen.getByRole('region', { name: 'Issue participants' }))
    expect(await participants.findByText('Unavailable user')).toBeInTheDocument()
    expect(participants.getByText('Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByText('changed status from To Do to In Progress')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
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

    fireEvent.change(textarea, { target: { value: 'An independent draft' } })
    const card = within(screen.getByText('Looks good').closest('article')!)
    fireEvent.click(card.getByRole('button', { name: 'Edit' }))
    const editArea = card.getByLabelText('Edit comment')
    expect(editArea).toHaveValue('**Looks good**')
    fireEvent.change(editArea, { target: { value: 'Edited comment' } })
    fireEvent.click(card.getByRole('button', { name: 'Save Changes' }))
    await waitFor(() => expect(updateIssueComment).toHaveBeenCalledWith('comment-own', 'Edited comment'))
    await waitFor(() => expect(card.queryByLabelText('Edit comment')).not.toBeInTheDocument())
    expect(textarea).toHaveValue('An independent draft')
    expect(screen.getByText('A teammate comment')).toBeInTheDocument()
  })

  it('inserts readable mention handles and stores the agreed UUID token', async () => {
    const mentionedUserId = '424924e2-cef9-4fa8-8e4e-072c7a36a29a'
    const storedComment = {
      ...ownComment,
      body: `@[${mentionedUserId}]`,
      data: { mentioned_user_ids: [mentionedUserId] },
    }
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [], next_cursor: null })
      .mockResolvedValue({ items: [storedComment], next_cursor: null })
    vi.mocked(getIssueParticipants).mockResolvedValue({ participants: [] })
    vi.mocked(getUsersByIds).mockImplementation(async (ids) => [
      ...users.filter((user) => ids.includes(user.id)),
      ...(ids.includes(mentionedUserId) ? [{ id: mentionedUserId, username: 'alan' }] : []),
    ])
    vi.mocked(searchUsers).mockResolvedValue([{ id: mentionedUserId, username: 'alan', display_name: 'Alan', profile_picture_url: 'https://images.example/alan.png' }])
    vi.mocked(createIssueComment).mockResolvedValue(storedComment)
    renderTimeline()
    const input = await screen.findByLabelText('Add a comment')
    fireEvent.change(input, { target: { value: '@al' } })
    const suggestion = await screen.findByRole('option')
    expect(within(suggestion).getByAltText('')).toHaveAttribute('src', 'https://images.example/alan.png')
    fireEvent.click(suggestion)
    expect(input).toHaveValue('@alan')
    fireEvent.click(screen.getByRole('button', { name: 'Comment' }))
    await waitFor(() => expect(createIssueComment).toHaveBeenCalledWith('issue-1', `@[${mentionedUserId}]`))
    expect(await screen.findByText('@alan')).toBeInTheDocument()
    expect(screen.queryByText(mentionedUserId)).not.toBeInTheDocument()
  })

  it('rejects blank edits and cancels without saving', async () => {
    renderTimeline()
    const card = within((await screen.findByText('Looks good')).closest('article')!)
    fireEvent.click(card.getByRole('button', { name: 'Edit' }))
    const editor = card.getByLabelText('Edit comment')
    fireEvent.change(editor, { target: { value: '   ' } })
    expect(card.getByRole('button', { name: 'Save Changes' })).toBeDisabled()
    fireEvent.submit(editor.closest('form')!)
    expect(updateIssueComment).not.toHaveBeenCalled()
    fireEvent.click(card.getByRole('button', { name: 'Cancel' }))
    expect(card.getByText('Looks good')).toBeInTheDocument()
    expect(updateIssueComment).not.toHaveBeenCalled()
  })

  it('prevents duplicate saves and preserves a failed edit for retry', async () => {
    let rejectSave!: (error: Error) => void
    vi.mocked(updateIssueComment).mockImplementationOnce(() => new Promise((_, reject) => {
      rejectSave = reject
    }))
    renderTimeline()
    const card = within((await screen.findByText('Looks good')).closest('article')!)
    fireEvent.click(card.getByRole('button', { name: 'Edit' }))
    const editor = card.getByLabelText('Edit comment')
    fireEvent.change(editor, { target: { value: 'Unsaved edit' } })
    fireEvent.submit(editor.closest('form')!)
    fireEvent.submit(editor.closest('form')!)
    await waitFor(() => expect(updateIssueComment).toHaveBeenCalledExactlyOnceWith('comment-own', 'Unsaved edit'))
    expect(card.getByRole('button', { name: 'Cancel' })).toBeDisabled()
    await act(async () => rejectSave(new Error('Offline')))
    expect(await card.findByRole('alert')).toHaveTextContent('Your comment could not be saved')
    expect(editor).toHaveValue('Unsaved edit')
    expect(card.getByRole('button', { name: 'Save Changes' })).toBeEnabled()
  })

  it('resolves a new comment author when the participant list still has its previous IDs', async () => {
    vi.mocked(getIssueParticipants).mockResolvedValue({ participants: ['user-c'] })
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [historyEntry], next_cursor: null })
      .mockResolvedValue({ items: [ownComment, historyEntry], next_cursor: null })
    renderTimeline()
    expect(await screen.findByText('grace')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Add a comment'), { target: { value: '**Looks good**' } })
    fireEvent.click(screen.getByRole('button', { name: 'Comment' }))
    await screen.findByText('Looks good', { selector: 'strong' })
    const comment = within(screen.getAllByRole('article')[1])
    expect(comment.getByText('Ada Lovelace')).toBeInTheDocument()
    await waitFor(() => expect(getUsersByIds).toHaveBeenLastCalledWith(['user-a', 'user-b', 'user-c'], expect.any(AbortSignal)))
    expect(getUsersByIds).toHaveBeenCalledTimes(2)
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
    await waitFor(() => expect(getIssueActivity).toHaveBeenCalledWith(
      'issue-1', 'next-page', 'all', expect.any(AbortSignal),
    ))
    expect(await screen.findByText('changed status from To Do to In Progress')).toBeInTheDocument()
  })

  it('keeps newer batch results when an earlier lookup resolves after pagination', async () => {
    let resolveInitial!: (users: UserSummary[]) => void
    vi.mocked(getUsersByIds).mockImplementationOnce(() => new Promise((resolve) => {
      resolveInitial = resolve
    }))
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: 'next-page' })
      .mockResolvedValueOnce({ items: [historyEntry], next_cursor: null })
    renderTimeline()
    await waitFor(() => expect(getUsersByIds).toHaveBeenCalledExactlyOnceWith(['user-a', 'user-c'], expect.any(AbortSignal)))
    fireEvent.click(screen.getByRole('button', { name: 'Load older activity' }))
    expect(await screen.findByText('grace')).toBeInTheDocument()
    await act(async () => {
      resolveInitial([{ id: 'user-a', display_name: 'Outdated name' }])
    })
    expect(screen.queryByText('Outdated name')).not.toBeInTheDocument()
    expect(screen.getAllByText('Ada Lovelace')).toHaveLength(2)
    expect(getUsersByIds).toHaveBeenCalledTimes(2)
    expect(getUsersByIds).toHaveBeenLastCalledWith(['user-a', 'user-b', 'user-c'], expect.any(AbortSignal))
  })

  it('polls for new and changed comments, removes deleted entries, and preserves both drafts', async () => {
    vi.useFakeTimers()
    const recentComment = {
      ...otherComment, id: 'recent-comment', actor_id: 'user-c',
      body: 'New from Alan', created_at: '2026-11-22T12:00:00Z',
    }
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [otherComment, ownComment, historyEntry], next_cursor: null })
      .mockResolvedValue({
        items: [recentComment, { ...ownComment, body: 'Changed elsewhere' }, historyEntry],
        next_cursor: null,
      })
    renderTimeline()
    await advance(50)
    const composer = screen.getByLabelText('Add a comment')
    fireEvent.change(composer, { target: { value: 'Composer draft' } })
    const ownCard = within(screen.getByText('Looks good').closest('article')!)
    fireEvent.click(ownCard.getByRole('button', { name: 'Edit' }))
    const editor = ownCard.getByLabelText('Edit comment')
    fireEvent.change(editor, { target: { value: 'Inline draft' } })
    await advance(4_000)
    expect(getIssueActivity).toHaveBeenCalledTimes(1)

    await advance(1_100)
    expect(getIssueActivity).toHaveBeenCalledTimes(2)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)
    expect(getUsersByIds).toHaveBeenCalledTimes(1)
    expect(editor).toHaveValue('Inline draft')
    expect(composer).toHaveValue('Composer draft')
    expect(screen.queryByText('A teammate comment')).not.toBeInTheDocument()
    const articles = screen.getAllByRole('article')
    expect(articles).toHaveLength(3)
    expect(articles[0]).toHaveTextContent('changed status')
    expect(articles[2]).toHaveTextContent('alan commented')
    expect(articles[2]).toHaveTextContent('New from Alan')
    expect(articles[2].querySelector('time')).toHaveAttribute('datetime', recentComment.created_at)
    fireEvent.click(ownCard.getByRole('button', { name: 'Cancel' }))
    expect(ownCard.getByText('Changed elsewhere')).toBeInTheDocument()
  })

  it('refreshes from the newest page and follows fresh cursors without duplicating overlapping entries', async () => {
    vi.useFakeTimers()
    const recentComment = { ...otherComment, id: 'recent-comment', body: 'Newest comment' }
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [otherComment, ownComment], next_cursor: 'old-cursor' })
      .mockResolvedValueOnce({ items: [historyEntry], next_cursor: null })
      .mockResolvedValueOnce({ items: [recentComment, otherComment], next_cursor: 'fresh-cursor' })
      .mockResolvedValueOnce({ items: [otherComment, ownComment, historyEntry], next_cursor: null })
    renderTimeline()
    await advance(50)
    fireEvent.click(screen.getByRole('button', { name: 'Load older activity' }))
    await advance(50)
    await advance(5_100)
    expect(vi.mocked(getIssueActivity).mock.calls.map(([, cursor]) => cursor))
      .toEqual([undefined, 'old-cursor', undefined, 'fresh-cursor'])
    const articles = screen.getAllByRole('article')
    expect(articles).toHaveLength(4)
    expect(articles[0]).toHaveTextContent('changed status')
    expect(articles[3]).toHaveTextContent('Newest comment')
    expect(screen.getAllByText('A teammate comment')).toHaveLength(1)
  })

  it('keeps activity through a temporary failure and recovers on the next poll', async () => {
    vi.useFakeTimers()
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: null })
      .mockRejectedValueOnce(new Error('Offline'))
      .mockResolvedValue({ items: [otherComment, ownComment], next_cursor: null })
    renderTimeline()
    await advance(50)
    await advance(5_100)
    expect(screen.getByRole('alert')).toHaveTextContent('Activity could not be refreshed.')
    expect(screen.getByText('Looks good')).toBeInTheDocument()
    await advance(5_100)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByText('A teammate comment')).toBeInTheDocument()
    expect(getIssueActivity).toHaveBeenCalledTimes(3)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)
  })

  it('hides cached private activity and stops polling when membership is revoked', async () => {
    vi.useFakeTimers()
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: null })
      .mockRejectedValue(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
    renderTimeline()
    await advance(50)
    expect(screen.getByText('Looks good')).toBeInTheDocument()
    await advance(5_100)
    expect(screen.getByRole('alert')).toHaveTextContent('Issue activity is unavailable.')
    expect(screen.queryByText('Looks good')).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Issue participants' })).not.toBeInTheDocument()
    await advance(60_000)
    expect(getIssueActivity).toHaveBeenCalledTimes(2)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)
  })

  it('refreshes participants at thirty seconds and aborts that read if activity access is revoked', async () => {
    vi.useFakeTimers()
    vi.mocked(getIssueParticipants)
      .mockResolvedValueOnce({ participants: ['user-a'] })
      .mockImplementation(() => new Promise(() => {}))
    renderTimeline()
    await advance(29_900)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)
    await advance(200)
    expect(getIssueParticipants).toHaveBeenCalledTimes(2)
    const signal = vi.mocked(getIssueParticipants).mock.lastCall?.[1]
    expect(signal?.aborted).toBe(false)
    vi.mocked(getIssueActivity).mockRejectedValue(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
    await advance(5_100)
    expect(screen.getByRole('alert')).toHaveTextContent('Issue activity is unavailable.')
    expect(signal?.aborted).toBe(true)
  })

  it('skips polling while hidden and does not overlap a slow activity read', async () => {
    vi.useFakeTimers()
    renderTimeline()
    await advance(50)
    focusManager.setFocused(false)
    await advance(30_100)
    expect(getIssueActivity).toHaveBeenCalledTimes(1)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)

    vi.mocked(getIssueActivity).mockImplementation(() => new Promise(() => {}))
    await act(async () => { focusManager.setFocused(true) })
    await advance(15_100)
    expect(getIssueActivity).toHaveBeenCalledTimes(2)
    expect(vi.mocked(getIssueActivity).mock.lastCall?.[3]?.aborted).toBe(false)
  })

  it('aborts an in-flight poll on unmount and schedules no further requests', async () => {
    vi.useFakeTimers()
    vi.mocked(getIssueActivity)
      .mockResolvedValueOnce({ items: [ownComment], next_cursor: null })
      .mockImplementation(() => new Promise(() => {}))
    const view = renderTimeline()
    await advance(50)
    await advance(5_100)
    const signal = vi.mocked(getIssueActivity).mock.lastCall?.[3]
    expect(signal?.aborted).toBe(false)
    view.unmount()
    expect(signal?.aborted).toBe(true)
    await advance(60_000)
    expect(getIssueActivity).toHaveBeenCalledTimes(2)
    expect(getIssueParticipants).toHaveBeenCalledTimes(1)
  })
})

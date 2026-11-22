
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getIssueWatchers,
  getNotifications,
  getUnreadCount,
  markNotificationRead,
  unwatchIssue,
  watchIssue,
} from '../api/notifications'
import { NotificationBell } from './NotificationBell'

vi.mock('../api/notifications', () => ({
  getNotifications: vi.fn(),
  getUnreadCount: vi.fn(),
  markNotificationRead: vi.fn(),
  getIssueWatchers: vi.fn(),
  watchIssue: vi.fn(),
  unwatchIssue: vi.fn(),
}))

const mockGetNotifications = vi.mocked(getNotifications)
const mockGetUnreadCount = vi.mocked(getUnreadCount)
const mockMarkRead = vi.mocked(markNotificationRead)

const sampleNotification = {
  id: 'notification-1',
  recipient_id: 'user-1',
  type: 'comment',
  issue_id: 'def0b54c-2efe-4e0f-8c48-d9e1f24910da',
  issue_key: 'DEMO-1',
  actor_id: 'user-2',
  data: {},
  created_at: '2026-11-20T10:00:00Z',
  read_at: null,
}

function CurrentLocation() {
  return <output aria-label="Current route">{useLocation().pathname}</output>
}

function renderBell() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/projects']}>
        <NotificationBell />
        <CurrentLocation />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
})

describe('NotificationBell', () => {
  beforeEach(() => {
    vi.clearAllMocks()

    mockGetNotifications.mockResolvedValue([])
    mockGetUnreadCount.mockResolvedValue({
      unread_count: 0,
    })
    mockMarkRead.mockResolvedValue(undefined)
    vi.mocked(getIssueWatchers).mockResolvedValue({ watcher_ids: [], watching: false })
  })

  it('opens and closes using the bell', () => {
    renderBell()

    const bell = screen.getByRole('button', {
      name: 'Notifications',
    })

    expect(bell).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(bell)

    expect(bell).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Notifications')).toBeInTheDocument()

    fireEvent.click(bell)

    expect(bell).toHaveAttribute('aria-expanded', 'false')
  })

  it('shows the empty state', async () => {
    renderBell()

    fireEvent.click(
      screen.getByRole('button', { name: 'Notifications' }),
    )

    expect(
      await screen.findByText('No notifications yet.'),
    ).toBeInTheDocument()
  })

  it('displays the unread count', async () => {
    mockGetUnreadCount.mockResolvedValue({
      unread_count: 3,
    })

    renderBell()

    expect(await screen.findByText('3')).toBeInTheDocument()
  })

  it('displays notifications returned by the API', async () => {
    mockGetNotifications.mockResolvedValue([
      sampleNotification,
    ])

    renderBell()

    fireEvent.click(
      screen.getByRole('button', { name: 'Notifications' }),
    )

    expect(
      await screen.findByText('DEMO-1'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('A new comment was added.'),
    ).toBeInTheDocument()

    expect(
      await screen.findByRole('button', { name: 'Watch issue' }),
    ).toBeInTheDocument()
  })

  it('opens the issue by UUID, closes the panel, and leaves the notification unread', async () => {
    mockGetNotifications.mockResolvedValue([sampleNotification])
    mockGetUnreadCount.mockResolvedValue({ unread_count: 1 })
    renderBell()
    const bell = screen.getByRole('button', { name: 'Notifications' })
    fireEvent.click(bell)
    const issueLink = await screen.findByRole('link', { name: 'DEMO-1 A new comment was added.' })
    expect(issueLink).toHaveAttribute('href', `/issues/${sampleNotification.issue_id}`)
    fireEvent.click(issueLink)
    expect(screen.getByLabelText('Current route')).toHaveTextContent(`/issues/${sampleNotification.issue_id}`)
    expect(bell).toHaveAttribute('aria-expanded', 'false')
    expect(mockMarkRead).not.toHaveBeenCalled()
    expect(screen.getByText('1')).toBeInTheDocument()
  })

  it('supports keyboard focus and native keyboard click activation', async () => {
    mockGetNotifications.mockResolvedValue([sampleNotification])
    renderBell()
    fireEvent.click(screen.getByRole('button', { name: 'Notifications' }))
    const issueLink = await screen.findByRole('link', { name: /DEMO-1/ })
    issueLink.focus()
    expect(issueLink).toHaveFocus()
    // jsdom does not synthesize an anchor click for Enter. Browsers emit a click with detail zero.
    fireEvent.click(issueLink, { detail: 0 })
    expect(screen.getByLabelText('Current route')).toHaveTextContent(`/issues/${sampleNotification.issue_id}`)
  })

  it.each([false, true])('keeps the watcher action independent of navigation (watching=%s)', async (watching) => {
    mockGetNotifications.mockResolvedValue([sampleNotification])
    vi.mocked(getIssueWatchers).mockResolvedValue({ watcher_ids: [], watching })
    vi.mocked(watchIssue).mockResolvedValue(undefined)
    vi.mocked(unwatchIssue).mockResolvedValue(undefined)
    renderBell()
    const bell = screen.getByRole('button', { name: 'Notifications' })
    fireEvent.click(bell)
    fireEvent.click(await screen.findByRole('button', { name: watching ? 'Unwatch issue' : 'Watch issue' }))
    await waitFor(() => {
      expect(watching ? unwatchIssue : watchIssue).toHaveBeenCalledWith(sampleNotification.issue_id)
    })
    expect(screen.getByLabelText('Current route')).toHaveTextContent('/projects')
    expect(bell).toHaveAttribute('aria-expanded', 'true')
    expect(mockMarkRead).not.toHaveBeenCalled()
  })

  it('marks a notification as read', async () => {
    mockGetNotifications.mockResolvedValue([
      sampleNotification,
    ])

    mockGetUnreadCount.mockResolvedValue({
      unread_count: 1,
    })

    renderBell()

    fireEvent.click(
      screen.getByRole('button', { name: 'Notifications' }),
    )

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Mark as read',
      }),
    )

    await waitFor(() => {
        expect(mockMarkRead).toHaveBeenCalledWith(
            'notification-1',
            expect.any(Object),
        )
    })

    await waitFor(() => {
      expect(mockGetUnreadCount).toHaveBeenCalledTimes(2)
    })
    expect(screen.getByLabelText('Current route')).toHaveTextContent('/projects')
    expect(screen.getByRole('button', { name: 'Notifications' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('does not show mark as read for read notifications', async () => {
    mockGetNotifications.mockResolvedValue([
      {
        ...sampleNotification,
        read_at: '2026-11-20T11:00:00Z',
      },
    ])

    renderBell()

    fireEvent.click(
      screen.getByRole('button', { name: 'Notifications' }),
    )

    expect(
      await screen.findByText('DEMO-1'),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Mark as read',
      }),
    ).not.toBeInTheDocument()
  })

  it('shows an error when notifications cannot load', async () => {
    mockGetNotifications.mockRejectedValue(
      new Error('API unavailable'),
    )

    renderBell()

    fireEvent.click(
      screen.getByRole('button', { name: 'Notifications' }),
    )

    expect(
      await screen.findByText('Unable to load notifications.'),
    ).toBeInTheDocument()
  })
})

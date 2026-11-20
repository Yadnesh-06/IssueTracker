
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getNotifications,
  getUnreadCount,
  markNotificationRead,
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

vi.mock('./WatchControl', () => ({
  WatchControl: ({ issueId }: { issueId: string }) => (
    <span>Watch control for {issueId}</span>
  ),
}))

const mockGetNotifications = vi.mocked(getNotifications)
const mockGetUnreadCount = vi.mocked(getUnreadCount)
const mockMarkRead = vi.mocked(markNotificationRead)

const sampleNotification = {
  id: 'notification-1',
  recipient_id: 'user-1',
  type: 'comment',
  issue_id: 'issue-1',
  issue_key: 'DEMO-1',
  actor_id: 'user-2',
  data: {},
  created_at: '2026-11-20T10:00:00Z',
  read_at: null,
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
      <NotificationBell />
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
      screen.getByText('Watch control for issue-1'),
    ).toBeInTheDocument()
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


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
  getIssueWatchers,
  unwatchIssue,
  watchIssue,
} from '../api/notifications'
import { WatchControl } from './WatchControl'

vi.mock('../api/notifications', () => ({
  getIssueWatchers: vi.fn(),
  watchIssue: vi.fn(),
  unwatchIssue: vi.fn(),
}))

const mockGetWatchers = vi.mocked(getIssueWatchers)
const mockWatch = vi.mocked(watchIssue)
const mockUnwatch = vi.mocked(unwatchIssue)

function renderWatchControl() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <WatchControl issueId="issue-123" />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
})

describe('WatchControl', () => {
  beforeEach(() => {
    vi.clearAllMocks()

    mockGetWatchers.mockResolvedValue({
      watcher_ids: [],
      watching: false,
    })

    mockWatch.mockResolvedValue(undefined)
    mockUnwatch.mockResolvedValue(undefined)
  })

  it('shows Watch when the user is not watching', async () => {
    renderWatchControl()

    expect(
      await screen.findByRole('button', {
        name: 'Watch issue',
      }),
    ).toBeInTheDocument()
  })

  it('calls the Watch API', async () => {
    renderWatchControl()

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Watch issue',
      }),
    )

    await waitFor(() => {
      expect(mockWatch).toHaveBeenCalledWith('issue-123')
    })

    expect(mockUnwatch).not.toHaveBeenCalled()
  })

  it('shows Unwatch when already watching', async () => {
    mockGetWatchers.mockResolvedValue({
      watcher_ids: ['user-1'],
      watching: true,
    })

    renderWatchControl()

    expect(
      await screen.findByRole('button', {
        name: 'Unwatch issue',
      }),
    ).toBeInTheDocument()
  })

  it('calls the Unwatch API', async () => {
    mockGetWatchers.mockResolvedValue({
      watcher_ids: ['user-1'],
      watching: true,
    })

    renderWatchControl()

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Unwatch issue',
      }),
    )

    await waitFor(() => {
      expect(mockUnwatch).toHaveBeenCalledWith('issue-123')
    })

    expect(mockWatch).not.toHaveBeenCalled()
  })

  it('shows an error when watcher status fails', async () => {
    mockGetWatchers.mockRejectedValue(
      new Error('Service unavailable'),
    )

    renderWatchControl()

    expect(
      await screen.findByText('Unable to load watch status'),
    ).toBeInTheDocument()
  })

  it('shows an error when watching fails', async () => {
    mockWatch.mockRejectedValue(
      new Error('Unable to watch issue'),
    )

    renderWatchControl()

    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Watch issue',
      }),
    )

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent('Unable to update watch status.')
  })
})

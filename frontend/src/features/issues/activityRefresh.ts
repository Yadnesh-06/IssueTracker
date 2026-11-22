import type { QueryClient } from '@tanstack/react-query'

const delayedRefreshTimers = new WeakMap<QueryClient, Map<string, number>>()

export const issueActivityQueryKey = (issueId: string) =>
  ['issueActivity', issueId] as const
export const issueActivitySyncKey = (issueId: string) =>
  ['issueActivitySync', issueId] as const

export function refreshIssueActivityAfterIssueUpdate(
  queryClient: QueryClient,
  issueId: string,
): void {
  const queryKey = issueActivityQueryKey(issueId)
  const syncKey = issueActivitySyncKey(issueId)
  const timers = delayedRefreshTimers.get(queryClient) ?? new Map<string, number>()
  delayedRefreshTimers.set(queryClient, timers)
  const previousTimer = timers.get(issueId)
  if (previousTimer !== undefined) window.clearTimeout(previousTimer)

  queryClient.setQueryData(syncKey, true)
  void queryClient.invalidateQueries({ queryKey, refetchType: 'all' })

  const timer = window.setTimeout(async () => {
    await queryClient.invalidateQueries({ queryKey, refetchType: 'all' })
    if (timers.get(issueId) === timer) {
      timers.delete(issueId)
      queryClient.setQueryData(syncKey, false)
    }
  }, 1_500)
  timers.set(issueId, timer)
}

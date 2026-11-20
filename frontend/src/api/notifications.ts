import { apiFetch } from './client'

export interface Notification {
  id: string
  recipient_id: string
  type: string
  issue_id: string
  issue_key: string
  actor_id: string
  data: Record<string, unknown>
  created_at: string
  read_at: string | null
}

export interface UnreadCountResponse {
  unread_count: number
}

export interface WatchersResponse {
  watcher_ids: string[]
  watching: boolean
}

export function getNotifications(): Promise<Notification[]> {
  return apiFetch<Notification[]>('/api/notifications')
}

export function getUnreadCount(): Promise<UnreadCountResponse> {
  return apiFetch<UnreadCountResponse>(
    '/api/notifications/unread-count',
  )
}

export function markNotificationRead(
  notificationId: string,
): Promise<void> {
  return apiFetch<void>(
    `/api/notifications/${notificationId}/read`,
    { method: 'PATCH' },
  )
}

export function getIssueWatchers(
  issueId: string,
): Promise<WatchersResponse> {
  return apiFetch<WatchersResponse>(
    `/api/issues/${issueId}/watchers`,
  )
}

export function watchIssue(issueId: string): Promise<void> {
  return apiFetch<void>(
    `/api/issues/${issueId}/watchers`,
    { method: 'POST' },
  )
}

export function unwatchIssue(issueId: string): Promise<void> {
  return apiFetch<void>(
    `/api/issues/${issueId}/watchers`,
    { method: 'DELETE' },
  )
}

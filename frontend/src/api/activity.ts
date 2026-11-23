import { apiFetch } from './client'

export interface ActivityEntry {
  id: string
  issue_id: string
  type: string
  actor_id: string
  body: string | null
  data: Record<string, unknown>
  created_at: string
  edited_at: string | null
}

export interface ActivityPage {
  items: ActivityEntry[]
  next_cursor: string | null
  worklog_total_minutes?: number | null
}

export type ActivityFilter = 'all' | 'comments' | 'history' | 'worklog'

export function getIssueActivity(
  issueId: string,
  cursor?: string,
  filter: ActivityFilter = 'all',
  signal?: AbortSignal,
): Promise<ActivityPage> {
  const params = new URLSearchParams({ order: 'desc', limit: '20' })
  if (filter !== 'all') params.set('filter', filter)
  if (cursor) params.set('cursor', cursor)
  return apiFetch<ActivityPage>(
    `/api/issues/${issueId}/activity?${params.toString()}`,
    { signal },
  )
}

export function getIssueParticipants(issueId: string, signal?: AbortSignal): Promise<{ participants: string[] }> {
  return apiFetch<{ participants: string[] }>(`/api/issues/${issueId}/participants`, { signal })
}

export function createIssueComment(
  issueId: string,
  body: string,
): Promise<ActivityEntry> {
  return apiFetch<ActivityEntry>(`/api/issues/${issueId}/comments`, {
    method: 'POST',
    body: JSON.stringify({ body }),
  })
}

export function updateIssueComment(
  commentId: string,
  body: string,
): Promise<ActivityEntry> {
  return apiFetch<ActivityEntry>(`/api/comments/${commentId}`, {
    method: 'PATCH',
    body: JSON.stringify({ body }),
  })
}

export function deleteIssueComment(commentId: string): Promise<void> {
  return apiFetch<void>(`/api/comments/${commentId}`, { method: 'DELETE' })
}

export function createIssueWorklog(
  issueId: string,
  data: { minutes: number; body: string | null; started_at: string },
): Promise<ActivityEntry> {
  return apiFetch<ActivityEntry>(`/api/issues/${issueId}/worklogs`, {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

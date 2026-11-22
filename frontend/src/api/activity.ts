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
}

export function getIssueActivity(
  issueId: string,
  cursor?: string,
): Promise<ActivityPage> {
  const params = new URLSearchParams({ order: 'asc', limit: '20' })
  if (cursor) params.set('cursor', cursor)
  return apiFetch<ActivityPage>(
    `/api/issues/${issueId}/activity?${params.toString()}`,
  )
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

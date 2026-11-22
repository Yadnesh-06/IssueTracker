import { apiFetch } from './client'

export type IssueComment = {
  id: string
  issue_id: string
  actor_id: string
  body: string
  created_at: string
}

export type CreateCommentPayload = {
  body: string
}

export function createIssueComment(
  issueId: string,
  payload: CreateCommentPayload,
): Promise<IssueComment> {
  return apiFetch<IssueComment>(
    `/api/issues/${issueId}/comments`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

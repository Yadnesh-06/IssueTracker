import { apiFetch } from './client'

export type IssueStatus = 'todo' | 'in_progress' | 'in_review' | 'done'
export type IssuePriority = 'none' | 'low' | 'medium' | 'high'
export type IssueType = 'task' | 'story' | 'bug'

export interface IssueListItem {
  id: string
  key: string
  type: IssueType
  title: string
  status: IssueStatus
  priority: IssuePriority
  assignee_id: string | null
  reporter_id: string
  parent_id: string | null
  parent_key: string | null
  sprint_id: string | null
  labels: string[]
  story_points: number | null
  due_date: string | null
  rank: string
  updated_at: string
}

export interface IssueDetail extends IssueListItem {
  project_id: string
  description: string | null
  start_date: string | null
  created_at: string
  subtasks: Array<{
    id: string
    key: string
    title: string
    status: IssueStatus
    assignee_id: string | null
    priority: IssuePriority
    type: IssueType
  }>
}

export interface IssueCreateRequest {
  project_id: string
  type: IssueType
  title: string
  priority: IssuePriority
  assignee_id?: string | null
  parent_id?: string | null
}

interface IssueListResponse {
  items: IssueListItem[]
  total: number
  limit: number
  offset: number
}

export interface IssueFilter {
  projectId: string
  sprint?: string
}

export interface RankNeighbors {
  before_id: string | null
  after_id: string | null
}

export function rankIssue(
  issueId: string,
  neighbors: RankNeighbors,
): Promise<{ id: string; rank: string }> {
  return apiFetch<{ id: string; rank: string }>(
    `/api/issues/${issueId}/rank`,
    { method: 'PATCH', body: JSON.stringify(neighbors) },
  )
}

export function updateIssueStatus(
  issueId: string,
  status: IssueStatus,
): Promise<{ id: string; status: IssueStatus }> {
  return apiFetch<{ id: string; status: IssueStatus }>(
    `/api/issues/${issueId}`,
    { method: 'PATCH', body: JSON.stringify({ status }) },
  )
}

export function updateIssueStoryPoints(
  issueId: string,
  storyPoints: number | null,
): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}`, {
    method: 'PATCH',
    body: JSON.stringify({ story_points: storyPoints }),
  })
}

export function updateIssueDates(
  issueId: string,
  dates: { start_date: string | null; due_date: string | null },
): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}`, {
    method: 'PATCH',
    body: JSON.stringify(dates),
  })
}

export function getIssueDetails(issueId: string): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}`)
}

export function createIssue(data: IssueCreateRequest): Promise<{ id: string; key: string }> {
  return apiFetch<{ id: string; key: string }>('/api/issues', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export async function getProjectIssues({
  projectId,
  sprint,
}: IssueFilter): Promise<IssueListItem[]> {
  const limit = 100
  const params = new URLSearchParams({
    project: projectId,
    limit: String(limit),
    offset: '0',
    order: 'rank',
  })

  if (sprint) {
    params.set('sprint', sprint)
  }

  const firstPage = await apiFetch<IssueListResponse>(
    `/api/issues?${params.toString()}`,
  )
  const items = [...firstPage.items]

  for (let offset = firstPage.limit; offset < firstPage.total; offset += limit) {
    params.set('offset', String(offset))
    const page = await apiFetch<IssueListResponse>(
      `/api/issues?${params.toString()}`,
    )
    items.push(...page.items)
  }

  return items
}

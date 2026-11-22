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

export interface IssueSubtask {
  id: string
  key: string
  title: string
  status: IssueStatus
  assignee_id: string | null
  priority: IssuePriority
  type: IssueType
}

export interface IssueLink {
  linked_issue_id: string
  linked_issue_key: string
  linked_issue_title: string
  link_type: string
}

export interface IssueDetail extends IssueListItem {
  project_id: string
  parent_key: string | null
  description: string | null
  start_date: string | null
  created_at: string
  subtasks: IssueSubtask[]
  issue_links: IssueLink[]
}

export interface CreateIssueInput {
  project_id: string
  type: IssueType
  title: string
  description?: string | null
  priority?: IssuePriority
  parent_id?: string | null
  assignee_id?: string | null
  labels?: string[]
  story_points?: number | null
  start_date?: string | null
  due_date?: string | null
}

export interface UpdateIssueInput {
  labels?: string[]
  story_points?: number | null
  start_date?: string | null
  due_date?: string | null
}

export function getIssue(issueId: string): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}`)
}

export function createIssue(
  input: CreateIssueInput,
): Promise<IssueListItem> {
  return apiFetch<IssueListItem>('/api/issues', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateIssue(
  issueId: string,
  input: UpdateIssueInput,
): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}


export function createIssueLink(
  issueId: string,
  linkedIssueId: string,
  linkType: 'blocks' | 'relates_to' | 'duplicates',
): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${issueId}/links`, {
    method: 'POST',
    body: JSON.stringify({
      linked_issue_id: linkedIssueId,
      link_type: linkType,
    }),
  })
}

export function deleteIssueLink(
  issueId: string,
  linkedIssueId: string,
): Promise<void> {
  return apiFetch<void>(`/api/issues/${issueId}/links/${linkedIssueId}`, {
    method: 'DELETE',
  })
}

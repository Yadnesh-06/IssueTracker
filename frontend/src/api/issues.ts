import { apiFetch } from './client'

export const issueTypes = { task: 'Task', story: 'Story', bug: 'Bug' } as const
export const issueStatuses = {
  todo: 'To Do',
  in_progress: 'In Progress',
  in_review: 'In Review',
  done: 'Done',
} as const
export const issueAssignmentPriorities = { low: 'Low', medium: 'Medium', high: 'High' } as const
export const issuePriorities = { none: 'None', ...issueAssignmentPriorities } as const

export type IssueStatus = keyof typeof issueStatuses
export type IssuePriority = keyof typeof issuePriorities
export type IssueAssignmentPriority = keyof typeof issueAssignmentPriorities

export type IssueType = keyof typeof issueTypes

export interface IssueFields {
  type: keyof typeof issueTypes
  title: string
  description: string | null
  priority: keyof typeof issuePriorities
  assignee_id: string | null
  labels: string[]
  story_points: string | number | null
  start_date: string | null
  due_date: string | null
}

type EditableIssueFields = Omit<IssueFields, 'description' | 'priority'> & {
  description: string
  priority: IssueAssignmentPriority
}

export type IssueCreate = Pick<EditableIssueFields, 'type' | 'title' | 'description' | 'priority'> &
  Partial<EditableIssueFields> & { project_id: string; parent_id?: string | null }

export type IssuePatch = Partial<EditableIssueFields & { status: keyof typeof issueStatuses }>

export interface IssueResponse extends IssueFields {
  id: string
  project_id: string
  number: number
  key: string
  status: keyof typeof issueStatuses
  reporter_id: string
  parent_id: string | null
  sprint_id?: string | null
  rank: string
  created_at: string
  updated_at: string
}

export type IssueListItem = Omit<IssueResponse, 'project_id' | 'number' | 'description' | 'start_date' | 'created_at'> &
  { parent_key: string | null }

export interface IssueDetail extends IssueListItem {
  project_id: string
  description: string | null
  start_date: string | null
  created_at: string
  subtasks: IssueSubtask[]
  issue_links?: IssueLink[]
}

interface IssueListResponse {
  items: IssueListItem[]
  total: number
  limit: number
  offset: number
}

export interface IssueFilters {
  project?: string
  sprint?: string
  status?: (keyof typeof issueStatuses)[]
  priority?: (keyof typeof issuePriorities)[]
  type?: (keyof typeof issueTypes)[]
  q?: string
  order?: 'rank' | '-created_at'
  limit: number
  offset: number
}

export function listIssues(filters: IssueFilters, signal?: AbortSignal) {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (Array.isArray(value)) {
      for (const item of value) params.append(name, item)
    } else if (value !== undefined && value !== '') {
      params.set(name, String(value))
    }
  }
  return apiFetch<IssueListResponse>(`/api/issues?${params}`, { signal })
}

export function createIssue(data: IssueCreate) {
  return apiFetch<IssueResponse>('/api/issues', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function getIssue(id: string, signal?: AbortSignal) {
  return apiFetch<IssueDetail>(`/api/issues/${encodeURIComponent(id)}`, { signal })
}

export function deleteIssue(id: string) {
  return apiFetch<void>(`/api/issues/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export function updateIssue(id: string, data: IssuePatch, signal?: AbortSignal) {
  return apiFetch<IssueDetail>(`/api/issues/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
    signal,
  })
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
    `/api/issues/${encodeURIComponent(issueId)}/rank`,
    { method: 'PATCH', body: JSON.stringify(neighbors), signal: AbortSignal.timeout(15_000) },
  )
}

export function updateIssueStatus(
  issueId: string,
  status: IssueStatus,
): Promise<{ id: string; status: IssueStatus }> {
  return updateIssue(issueId, { status }, AbortSignal.timeout(15_000))
}

export function updateIssueStoryPoints(issueId: string, storyPoints: number | null) {
  return updateIssue(issueId, { story_points: storyPoints })
}

export function updateIssueDates(
  issueId: string,
  dates: { start_date: string | null; due_date: string | null },
) {
  return updateIssue(issueId, dates)
}

export const getIssueDetails = getIssue

export async function getProjectIssues({
  projectId,
  sprint,
}: IssueFilter, signal?: AbortSignal): Promise<IssueListItem[]> {
  const limit = 100
  const items: IssueListItem[] = []

  for (let offset = 0; ;) {
    const page = await listIssues({ project: projectId, sprint, limit, offset, order: 'rank' }, signal)
    items.push(...page.items)
    offset += page.items.length
    if (!page.items.length || offset >= page.total) return items
  }
}

export interface IssueSubtask {
  id: string
  key: string
  title: string
  status: IssueStatus
  assignee_id: string | null
  priority?: IssuePriority
  type: IssueType
}

export interface IssueLink {
  linked_issue_id: string
  linked_issue_key: string
  linked_issue_title: string
  link_type: string
}

export function createIssueLink(
  issueId: string,
  linkedIssueId: string,
  linkType: 'blocks' | 'relates_to' | 'duplicates',
): Promise<IssueDetail> {
  return apiFetch<IssueDetail>(`/api/issues/${encodeURIComponent(issueId)}/links`, {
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
  return apiFetch<void>(`/api/issues/${encodeURIComponent(issueId)}/links/${encodeURIComponent(linkedIssueId)}`, {
    method: 'DELETE',
  })
}

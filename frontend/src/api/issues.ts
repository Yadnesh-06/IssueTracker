import { apiFetch } from './client'

export const issueTypes = { task: 'Task', story: 'Story', bug: 'Bug' } as const
export const issueStatuses = {
  todo: 'To Do',
  in_progress: 'In Progress',
  in_review: 'In Review',
  done: 'Done',
} as const
export const issuePriorities = { none: 'None', low: 'Low', medium: 'Medium', high: 'High' } as const

export interface IssueFields {
  type: keyof typeof issueTypes
  title: string
  description: string | null
  priority: keyof typeof issuePriorities
  assignee_id: string | null
  labels: string[]
  story_points: string | null
  start_date: string | null
  due_date: string | null
}

export type IssueCreate = Pick<IssueFields, 'type' | 'title'> &
  Partial<IssueFields> & { project_id: string; parent_id?: string | null }

export type IssuePatch = Partial<IssueFields & { status: keyof typeof issueStatuses }>

export interface IssueResponse extends IssueFields {
  id: string
  project_id: string
  number: number
  key: string
  status: keyof typeof issueStatuses
  reporter_id: string
  parent_id: string | null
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
  subtasks: Pick<IssueListItem, 'id' | 'key' | 'title' | 'status' | 'assignee_id' | 'type'>[]
}

interface IssueListResponse {
  items: IssueListItem[]
  total: number
  limit: number
  offset: number
}

export interface IssueFilters {
  project?: string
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

export function updateIssue(id: string, data: IssuePatch) {
  return apiFetch<IssueDetail>(`/api/issues/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

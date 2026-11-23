import { apiFetch } from './client'

export type SprintState = 'planned' | 'active' | 'completed'

export interface Sprint {
  id: string
  project_id: string
  name: string
  goal: string | null
  state: SprintState
  start_date: string | null
  end_date: string | null
  created_at: string
}

export interface SprintCreate {
  project_id: string
  name: string
  goal?: string | null
  start_date?: string | null
  end_date?: string | null
}

interface SprintListResponse {
  items: Sprint[]
}

export function getProjectSprints(projectId: string): Promise<SprintListResponse> {
  const params = new URLSearchParams({ project: projectId })
  return apiFetch<SprintListResponse>(`/api/sprints?${params.toString()}`)
}

export function createSprint(data: SprintCreate): Promise<Sprint> {
  return apiFetch<Sprint>('/api/sprints', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function startSprint(id: string): Promise<Sprint> {
  return apiFetch<Sprint>(`/api/sprints/${encodeURIComponent(id)}/start`, { method: 'POST' })
}

export function completeSprint(id: string): Promise<{ sprint: Sprint; moved_issue_ids: string[] }> {
  return apiFetch(`/api/sprints/${encodeURIComponent(id)}/complete`, { method: 'POST' })
}

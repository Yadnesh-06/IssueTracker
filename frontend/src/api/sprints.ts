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

interface SprintListResponse {
  items: Sprint[]
}

export function getProjectSprints(projectId: string): Promise<SprintListResponse> {
  const params = new URLSearchParams({ project: projectId })
  return apiFetch<SprintListResponse>(`/api/sprints?${params.toString()}`)
}

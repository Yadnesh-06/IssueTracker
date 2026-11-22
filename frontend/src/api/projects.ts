import { apiFetch } from './client'

export interface ProjectInput {
  key: string
  name: string
}

export interface Project extends ProjectInput {
  id: string
  issue_counter: number
  created_by: string | null
  created_at: string
}

export function listProjects(limit: number, offset: number, signal?: AbortSignal) {
  return apiFetch<Project[]>(`/api/projects?limit=${limit}&offset=${offset}`, { signal })
}

export function createProject(data: ProjectInput) {
  return apiFetch<Project>('/api/projects', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export async function getProjects(): Promise<Project[]> {
  const pageSize = 100
  const projects: Project[] = []

  for (let offset = 0; ; offset += pageSize) {
    const page = await listProjects(pageSize, offset)
    projects.push(...page)
    if (page.length < pageSize) return projects
  }
}

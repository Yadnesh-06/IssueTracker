import { apiFetch } from './client'

export interface Project {
  id: string
  key: string
  name: string
  issue_counter: number
  created_by: string | null
  created_at: string
}

export async function getProjects(): Promise<Project[]> {
  const pageSize = 100
  const projects: Project[] = []

  for (let offset = 0; ; offset += pageSize) {
    const page = await apiFetch<Project[]>(
      `/api/projects?limit=${pageSize}&offset=${offset}`,
    )
    projects.push(...page)
    if (page.length < pageSize) break
  }

  return projects
}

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


export interface ProjectMember {
  id: string
  project_id: string
  user_id: string
  role: 'admin' | 'member'
  added_at: string
}

function membersPath(projectId: string) {
  return `/api/projects/${encodeURIComponent(projectId)}/members`
}

export function getProjectMembers(projectId: string, signal?: AbortSignal) {
  return apiFetch<ProjectMember[]>(membersPath(projectId), { signal })
}

export function addProjectMember(projectId: string, userId: string) {
  return apiFetch<ProjectMember>(membersPath(projectId), {
    method: 'POST',
    body: JSON.stringify({ user_id: userId }),
  })
}

export function removeProjectMember(projectId: string, userId: string) {
  return apiFetch<void>(`${membersPath(projectId)}/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  })
}

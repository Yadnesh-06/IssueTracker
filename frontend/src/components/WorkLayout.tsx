import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useLocation, useMatch, useNavigate } from 'react-router-dom'
import type { Project } from '../api/projects'
import { getCurrentUser } from '../api/auth_frontend'
import { useAuth } from '../auth/useAuth'
import { projectPageQuery, projectPageSize } from '../features/projects/projectQueries'
import { NotificationBell } from './NotificationBell'
import { ProjectMark } from './ProjectMark'

export function WorkLayout() {
  const { user, logout, updateUser } = useAuth()
  const navigate = useNavigate()
  const { pathname, search, state } = useLocation()
  const createRoute = useMatch('/projects/:projectId/issues/new')
  const previousSearch = typeof state?.listPath === 'string' ? state.listPath.split('?')[1] : undefined
  const selectedProject = new URLSearchParams(search || previousSearch).get('project') ?? createRoute?.params.projectId
  const inIssues = pathname.startsWith('/issues') || Boolean(createRoute)
  const queryClient = useQueryClient()
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const imageRetryUsed = useRef(false)
  const { data: projects } = useQuery(projectPageQuery(0))
  const firstPageMatch = projects?.find((project) => project.id === selectedProject)
  const { data: otherPageMatch } = useQuery({
    queryKey: ['projects', 'lookup', selectedProject],
    enabled: Boolean(selectedProject && !firstPageMatch && projects && projects.length > projectPageSize),
    queryFn: async ({ signal }) => {
      const cached = queryClient.getQueriesData<Project[]>({
        queryKey: ['projects'],
        predicate: ({ queryKey }) => typeof queryKey[1] === 'number',
      })
      const found = cached.flatMap(([, page]) => page ?? []).find((project) => project.id === selectedProject)
      if (found) return found

      for (let offset = projectPageSize; !signal.aborted; offset += projectPageSize) {
        const page = await queryClient.fetchQuery(projectPageQuery(offset))
        const match = page.find((project) => project.id === selectedProject)
        if (match || page.length <= projectPageSize) return match ?? null
      }
      return null
    },
  })
  const project = firstPageMatch ?? otherPageMatch ?? undefined
  const shortcuts = projects?.slice(0, projectPageSize) ?? []
  if (project && !shortcuts.some(({ id }) => id === project.id)) shortcuts.push(project)
  const userLabel = user?.display_name || user?.username

  async function refreshProfilePicture() {
    if (!user || imageRetryUsed.current) return
    imageRetryUsed.current = true

    try {
      const freshUser = await getCurrentUser()
      updateUser(freshUser)
    } catch {
      // Keep the initials fallback when the picture URL cannot be refreshed.
    }
  }

  async function handleLogout() {
    setIsLoggingOut(true)
    try {
      await logout()
    } catch (error) {
      console.error('Logout request failed:', error)
    } finally {
      navigate('/login', { replace: true })
    }
  }

  return (
    <div className="work-app">
      <a className="work-skip" href="#work-content">Skip to content</a>
      <header className="work-header">
        <Link to="/projects" className="work-brand">
          <span className="work-brand-mark" aria-hidden="true">T</span>
          <span>Team<span className="work-brand-accent">IssueTracker</span></span>
        </Link>
        <div className="work-header-actions">
          <NotificationBell />
          {userLabel && (
            <Link to="/profile" className="work-account" aria-label={`${userLabel} profile`}>
              <span className="work-avatar" aria-hidden="true">
                {user.profile_picture_url ? (
                  <img
                    src={user.profile_picture_url}
                    alt=""
                    onError={() => void refreshProfilePicture()}
                    onLoad={() => { imageRetryUsed.current = false }}
                  />
                ) : userLabel.slice(0, 1).toUpperCase()}
              </span>
              <span className="work-account-name">{userLabel}</span>
            </Link>
          )}
          <button type="button" disabled={isLoggingOut} onClick={() => void handleLogout()}>
            {isLoggingOut ? 'Logging out…' : 'Logout'}
          </button>
        </div>
      </header>
      <aside className="work-sidebar">
        <nav aria-label="Workspace" className="work-nav">
          <p className="work-nav-label">Workspace</p>
          <NavLink to="/projects" end><span aria-hidden="true">▦</span> Projects</NavLink>
          <Link to="/issues" aria-current={inIssues ? (selectedProject ? 'location' : 'page') : undefined}>
            <span aria-hidden="true">☷</span> Issues
          </Link>
        </nav>
        {shortcuts.length > 0 && (
          <nav aria-label="Project shortcuts" className="work-nav work-project-nav">
            <p className="work-nav-label">Projects</p>
            {shortcuts.map((project) => (
              <Link key={project.id} to={`/issues?project=${encodeURIComponent(project.id)}`}
                aria-current={selectedProject === project.id ? 'page' : undefined}>
                <ProjectMark projectKey={project.key} />
                <span>{project.name}</span>
              </Link>
            ))}
          </nav>
        )}
      </aside>
      <main id="work-content" tabIndex={-1} className="work-main"><Outlet context={{ project }} /></main>
    </div>
  )
}

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { projectPageQuery, projectPageSize } from '../features/projects/projectQueries'
import { NotificationBell } from './NotificationBell'
import { ProjectMark } from './ProjectMark'

export function WorkLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const selectedProject = new URLSearchParams(search).get('project') ?? pathname.match(/^\/projects\/([^/]+)\/issues\/new$/)?.[1]
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const { data: projects } = useQuery(projectPageQuery(0))
  const userLabel = user?.display_name || user?.username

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
            <div className="work-account">
              <span className="work-avatar" aria-hidden="true">{userLabel.slice(0, 1).toUpperCase()}</span>
              <span className="work-account-name">{userLabel}</span>
            </div>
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
          <Link to="/issues" aria-current={pathname.startsWith('/issues') && !selectedProject ? 'page' : undefined}>
            <span aria-hidden="true">☷</span> Issues
          </Link>
        </nav>
        {!!projects?.length && (
          <nav aria-label="Project shortcuts" className="work-nav work-project-nav">
            <p className="work-nav-label">Projects</p>
            {projects.slice(0, projectPageSize).map((project) => (
              <Link key={project.id} to={`/issues?project=${encodeURIComponent(project.id)}`}
                aria-current={selectedProject === project.id ? 'page' : undefined}>
                <ProjectMark projectKey={project.key} />
                <span>{project.name}</span>
              </Link>
            ))}
          </nav>
        )}
      </aside>
      <main id="work-content" tabIndex={-1} className="work-main"><Outlet /></main>
    </div>
  )
}

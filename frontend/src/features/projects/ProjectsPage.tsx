import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { useState } from 'react'

import { useAuth } from '../../auth/useAuth'
import { getProjects } from '../../api/projects'
import { NotificationBell } from '../../components/NotificationBell'

export function ProjectsPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const projectsQuery = useQuery({
    queryKey: ['projects'],
    queryFn: getProjects,
  })

  async function handleLogout() {
    setIsLoggingOut(true)
    try {
      await logout()
    } catch (error) {
      console.error('Logout request failed:', error)
    } finally {
      setIsLoggingOut(false)
      navigate('/login', { replace: true })
    }
  }

  return (
    <main className="workspace-page">
      <header className="workspace-topbar">
        <Link className="workspace-brand" to="/projects" aria-label="IssueTracker home">
          <span className="workspace-brand-mark">T</span>
          <span>TeamIssueTracker</span>
        </Link>
        <div className="workspace-topbar-actions">
          <span className="workspace-user">{user?.username}</span>
          <NotificationBell />
          <button className="workspace-quiet-button" type="button" onClick={() => void handleLogout()} disabled={isLoggingOut}>
            {isLoggingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>

      <section className="workspace-content">
        <div className="workspace-page-heading">
          <div>
            <p className="workspace-eyebrow">YOUR WORKSPACE</p>
            <h1>Projects</h1>
            <p className="workspace-muted">Choose a project to open its backlog or board.</p>
          </div>
          <div className="workspace-heading-mark" aria-hidden="true">↗</div>
        </div>

        {projectsQuery.isPending && (
          <div className="workspace-state" role="status">Loading your projects…</div>
        )}
        {projectsQuery.isError && (
          <div className="workspace-state workspace-state-error" role="alert">
            We couldn’t load projects. Refresh the page to try again.
          </div>
        )}
        {projectsQuery.isSuccess && projectsQuery.data.length === 0 && (
          <div className="workspace-state">
            <span className="workspace-empty-icon" aria-hidden="true">◫</span>
            <h2>No projects yet</h2>
            <p>Projects will appear here when they’re available to your account.</p>
          </div>
        )}
        {projectsQuery.isSuccess && projectsQuery.data.length > 0 && (
          <div className="project-grid">
            {projectsQuery.data.map((project, index) => (
              <article className="project-card" key={project.id}>
                <div className={`project-card-icon project-card-icon-${index % 4}`} aria-hidden="true">
                  {project.key.slice(0, 1)}
                </div>
                <div className="project-card-main">
                  <p className="project-key">{project.key}</p>
                  <h2>{project.name}</h2>
                  <p className="workspace-muted">{project.issue_counter} issues created</p>
                </div>
                <div className="project-card-links">
                  <Link to={`/projects/${project.id}/backlog`}>Backlog <span aria-hidden="true">→</span></Link>
                  <Link to={`/projects/${project.id}/board`}>Board <span aria-hidden="true">→</span></Link>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  )
}

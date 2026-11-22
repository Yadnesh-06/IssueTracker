import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'

import type { Project } from '../../api/projects'
import { NotificationBell } from '../../components/NotificationBell'

interface ProjectWorkspaceProps {
  project: Project
  view: 'backlog' | 'board' | 'members'
  children: ReactNode
}

export function ProjectWorkspace({ project, view, children }: ProjectWorkspaceProps) {
  return (
    <main className="workspace-page">
      <header className="workspace-topbar">
        <Link className="workspace-brand" to="/projects" aria-label="TeamIssueTracker projects">
          <span className="workspace-brand-mark">T</span>
          <span>TeamIssueTracker</span>
        </Link>
        <div className="workspace-topbar-actions">
          <NotificationBell />
        </div>
      </header>

      <div className="workspace-content workspace-project-content">
        <div className="project-breadcrumbs">
          <Link to="/projects">Projects</Link>
          <span aria-hidden="true">/</span>
          <span>{project.key}</span>
        </div>
        <div className="project-workspace-heading">
          <div>
            <p className="workspace-eyebrow">{project.key}</p>
            <h1>{project.name}</h1>
          </div>
          <nav className="project-view-tabs" aria-label="Project views">
            <NavLink to={`/issues?project=${encodeURIComponent(project.id)}`} className="project-view-tab">
              Issues
            </NavLink>
            <NavLink
              to={`/projects/${project.id}/backlog`}
              className={view === 'backlog' ? 'project-view-tab active' : 'project-view-tab'}
              aria-current={view === 'backlog' ? 'page' : undefined}
            >
              <span aria-hidden="true">☷</span> Backlog
            </NavLink>
            <NavLink
              to={`/projects/${project.id}/board`}
              className={view === 'board' ? 'project-view-tab active' : 'project-view-tab'}
              aria-current={view === 'board' ? 'page' : undefined}
            >
              <span aria-hidden="true">▦</span> Board
            </NavLink>
            <NavLink
              to={`/projects/${project.id}/members`}
              className={view === 'members' ? 'project-view-tab active' : 'project-view-tab'}
              aria-current={view === 'members' ? 'page' : undefined}
            >
              Members
            </NavLink>
          </nav>
        </div>
        {children}
      </div>
    </main>
  )
}

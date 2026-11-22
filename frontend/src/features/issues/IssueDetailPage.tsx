import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { getIssueDetails, type IssueStatus } from '../../api/issues'
import { NotificationBell } from '../../components/NotificationBell'
import { ActivityTimeline } from './ActivityTimeline'

const statusNames: Record<IssueStatus, string> = {
  todo: 'To Do',
  in_progress: 'In Progress',
  in_review: 'In Review',
  done: 'Done',
}

export function IssueDetailPage() {
  const { issueId } = useParams()
  const issueQuery = useQuery({
    queryKey: ['issue', issueId],
    queryFn: () => getIssueDetails(issueId!),
    enabled: Boolean(issueId),
  })
  const issue = issueQuery.data

  if (issueQuery.isPending) {
    return <main className="workspace-page"><p className="workspace-state" role="status">Loading issue…</p></main>
  }
  if (issueQuery.isError || !issue) {
    return <main className="workspace-page"><p className="workspace-state workspace-state-error" role="alert">This issue could not be loaded.</p></main>
  }

  return (
    <main className="workspace-page">
      <header className="workspace-topbar">
        <Link className="workspace-brand" to="/projects" aria-label="TeamIssueTracker projects">
          <span className="workspace-brand-mark">T</span>
          <span>TeamIssueTracker</span>
        </Link>
        <div className="workspace-topbar-actions"><NotificationBell /></div>
      </header>
      <div className="workspace-content issue-detail-content">
        <nav className="project-breadcrumbs" aria-label="Breadcrumb">
          <Link to="/projects">Projects</Link>
          <span aria-hidden="true">/</span>
          <Link to={`/projects/${issue.project_id}/board`}>Board</Link>
          <span aria-hidden="true">/</span>
          <span>{issue.key}</span>
        </nav>
        <section className="issue-detail-card">
          <div className="issue-detail-keyline">
            <span className={`issue-type issue-type-${issue.type}`}>{issue.type}</span>
            <span>{issue.key}</span>
          </div>
          <h1>{issue.title}</h1>
          <div className="issue-detail-meta">
            <span className={`issue-status-tag issue-status-${issue.status}`}>{statusNames[issue.status]}</span>
            <span className={`issue-priority issue-priority-${issue.priority}`}>{issue.priority === 'none' ? 'No priority' : `${issue.priority[0].toUpperCase()}${issue.priority.slice(1)}`}</span>
            <span>Created {new Date(issue.created_at).toLocaleDateString()}</span>
          </div>
          <div className="issue-detail-description">
            <h2>Description</h2>
            {issue.description ? <p>{issue.description}</p> : <p className="workspace-muted">No description provided.</p>}
          </div>
        </section>
        <ActivityTimeline issueId={issue.id} />
      </div>
    </main>
  )
}

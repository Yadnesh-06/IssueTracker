import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ApiError } from '../../api/ApiError'
import { IssuePriorityBadge, IssueStatusBadge, IssueTypeBadge } from './IssueBadges'
import { WorkError } from '../../components/WorkError'
import { issueDetailQuery } from './issueDetailQuery'

export function IssueDetailPage() {
  const { issueId = '' } = useParams()
  const { state } = useLocation()
  const { data: issue, isPending, error, refetch } = useQuery(issueDetailQuery(issueId))
  const projectPath = issue ? `/issues?project=${encodeURIComponent(issue.project_id)}` : '/issues'
  const listPath = state?.listPath ?? projectPath

  if (isPending) return <p className="work-panel work-state" role="status">Loading issue…</p>
  if (!issue) {
    const notFound = error instanceof ApiError && error.status === 404
    return (
      <>
        <nav className="work-breadcrumb" aria-label="Breadcrumb"><Link to={listPath}>Back to issues</Link></nav>
        <div className="work-heading"><h1>{notFound ? 'Issue not found' : 'Unable to load issue'}</h1></div>
        {notFound && <p className="work-panel work-state">This issue could not be found.</p>}
        {!notFound && <WorkError error={error} fallback="Try loading the issue again." retry={() => void refetch()} />}
      </>
    )
  }

  const details = [
    ['Assignee', issue.assignee_id ?? 'Unassigned'],
    ['Reporter', issue.reporter_id],
    ['Start date', issue.start_date ?? '—'],
    ['Due date', issue.due_date ?? '—'],
    ['Story points', issue.story_points ?? '—'],
    ['Created', new Date(issue.created_at).toLocaleString()],
    ['Updated', new Date(issue.updated_at).toLocaleString()],
  ]

  return (
    <>
      <nav aria-label="Issue navigation" className="work-breadcrumb">
        <Link to={listPath}>Back to issues</Link>
        <span aria-hidden="true">/</span>
        <Link to={projectPath}>Project {issue.key.split('-')[0]}</Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page">{issue.key}</span>
      </nav>
      <div className="work-heading">
        <div className="work-detail-title">
          <IssueTypeBadge type={issue.type} />
          <h1>{issue.title}</h1>
        </div>
        <Link className="work-primary" to="edit" state={{ listPath }}>Edit issue</Link>
      </div>
      {error && <WorkError error={error} fallback="Unable to refresh issue." retry={() => void refetch()} />}
      <div className="work-detail">
        <div className="work-detail-main">
          <section className="work-panel">
            <h2>Description</h2>
            <p className={issue.description ? 'work-description' : 'work-muted'}>{issue.description || 'No description.'}</p>
          </section>
          {issue.parent_id && (
            <section className="work-panel">
              <h2>Parent issue</h2>
              <Link to={`/issues/${issue.parent_id}`} state={{ listPath }}>{issue.parent_key ?? issue.parent_id}</Link>
            </section>
          )}
          <section className="work-panel">
            <h2>Subtasks</h2>
            {issue.subtasks.length === 0 ? <p className="work-muted">No subtasks.</p> : (
              <ul className="work-rows">
                {issue.subtasks.map((subtask) => (
                  <li key={subtask.id}>
                    <Link to={`/issues/${subtask.id}`} state={{ listPath }}>{subtask.key} {subtask.title}</Link>
                    <IssueStatusBadge status={subtask.status} />
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
        <section className="work-panel work-detail-metadata" aria-labelledby="issue-details-title">
          <h2 id="issue-details-title">Details</h2>
          <dl>
            <div><dt>Status</dt><dd><IssueStatusBadge status={issue.status} /></dd></div>
            <div><dt>Priority</dt><dd><IssuePriorityBadge priority={issue.priority} /></dd></div>
            <div>
              <dt>Labels</dt>
              <dd>{issue.labels.length ? (
                <ul className="work-detail-labels">{issue.labels.map((label, index) => <li key={`${index}-${label}`}>{label}</li>)}</ul>
              ) : 'None'}</dd>
            </div>
            {details.map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
            ))}
          </dl>
        </section>
      </div>
    </>
  )
}

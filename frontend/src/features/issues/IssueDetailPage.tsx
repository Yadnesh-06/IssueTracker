import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ApiError } from '../../api/ApiError'
import { getIssue, issuePriorities, issueStatuses, issueTypes } from '../../api/issues'
import { WorkError } from '../../components/WorkError'

export function issueDetailQuery(id: string) {
  return {
    queryKey: ['issue', id],
    queryFn: ({ signal }: { signal: AbortSignal }) => getIssue(id, signal),
    retry: (count: number, error: Error) =>
      count < 1 && !(error instanceof ApiError && error.status < 500),
  }
}

export function projectIssuesPath(projectId: string) {
  return `/issues?project=${encodeURIComponent(projectId)}`
}

export function IssueDetailPage() {
  const { issueId = '' } = useParams()
  const { state } = useLocation()
  const { data: issue, isPending, error, refetch } = useQuery(issueDetailQuery(issueId))
  const listPath = state?.listPath ?? (issue ? projectIssuesPath(issue.project_id) : '/issues')

  if (isPending) return <p role="status">Loading issue…</p>
  if (!issue) {
    const notFound = error instanceof ApiError && error.status === 404
    return (
      <>
        <Link to={listPath}>Back to issues</Link>
        <h1>{notFound ? 'Issue not found' : 'Unable to load issue'}</h1>
        {!notFound && <WorkError error={error} fallback="Try loading the issue again." retry={() => void refetch()} />}
      </>
    )
  }

  const details = [
    ['Type', issueTypes[issue.type]],
    ['Status', issueStatuses[issue.status]],
    ['Priority', issuePriorities[issue.priority]],
    ['Assignee', issue.assignee_id ?? 'Unassigned'],
    ['Reporter', issue.reporter_id],
    ['Labels', issue.labels.join(', ') || 'None'],
    ['Start date', issue.start_date ?? '—'],
    ['Due date', issue.due_date ?? '—'],
    ['Story points', issue.story_points ?? '—'],
    ['Created', new Date(issue.created_at).toLocaleString()],
    ['Updated', new Date(issue.updated_at).toLocaleString()],
  ]

  return (
    <>
      <nav aria-label="Issue navigation" className="work-actions">
        <Link to={listPath}>Back to issues</Link>
        <Link to={projectIssuesPath(issue.project_id)}>Project {issue.key.split('-')[0]}</Link>
      </nav>
      <div className="work-heading work-results">
        <div>
          <p className="work-key">{issue.key}</p>
          <h1>{issue.title}</h1>
        </div>
      </div>
      {error && <WorkError error={error} fallback="Unable to refresh issue." retry={() => void refetch()} />}
      <div className="work-detail">
        <div className="work-detail-main">
          <section className="work-panel">
            <h2>Description</h2>
            <p className="work-description">{issue.description || 'No description.'}</p>
          </section>
          <section className="work-panel">
            <h2>Subtasks</h2>
            {issue.subtasks.length === 0 ? <p>No subtasks.</p> : (
              <ul className="work-rows">
                {issue.subtasks.map((subtask) => (
                  <li key={subtask.id}>
                    <Link to={`/issues/${subtask.id}`} state={{ listPath }}>{subtask.key} {subtask.title}</Link>
                    <span>{issueStatuses[subtask.status]}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
        <section className="work-panel">
          <h2>Details</h2>
          <dl>
            {details.map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
            ))}
            <div>
              <dt>Parent</dt>
              <dd>{issue.parent_id
                ? <Link to={`/issues/${issue.parent_id}`} state={{ listPath }}>{issue.parent_key ?? issue.parent_id}</Link>
                : '—'}</dd>
            </div>
          </dl>
        </section>
      </div>
    </>
  )
}

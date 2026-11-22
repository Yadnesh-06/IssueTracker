import { useQuery } from '@tanstack/react-query'
import { Link, useOutletContext, useSearchParams } from 'react-router-dom'
import { type SubmitEvent } from 'react'
import { issuePriorities, issueStatuses, issueTypes, listIssues } from '../../api/issues'
import { ApiError } from '../../api/ApiError'
import type { Project } from '../../api/projects'
import { ProjectMark } from '../../components/ProjectMark'
import { IssuePriorityBadge, IssueStatusBadge, IssueTypeBadge } from './IssueBadges'
import { WorkError } from '../../components/WorkError'

const pageSize = 20
const filterGroups = [
  { name: 'status', label: 'Status', options: issueStatuses },
  { name: 'priority', label: 'Priority', options: issuePriorities },
  { name: 'type', label: 'Type', options: issueTypes },
] as const

function selectedOptions<T extends string>(params: URLSearchParams, key: string, options: Record<T, string>) {
  return (Object.keys(options) as T[]).filter((value) => params.getAll(key).includes(value))
}

export function IssueListPage() {
  const [params, setParams] = useSearchParams()
  const projectInfo = useOutletContext<{ project?: Project } | null>()?.project
  const project = params.get('project') || undefined
  const title = params.get('q')?.trim() ?? ''
  const requestedOffset = Number(params.get('offset'))
  const offset = Number.isSafeInteger(requestedOffset) && requestedOffset >= 0 ? requestedOffset : 0
  const filters = {
    project,
    status: selectedOptions(params, 'status', issueStatuses),
    priority: selectedOptions(params, 'priority', issuePriorities),
    type: selectedOptions(params, 'type', issueTypes),
    q: title,
    limit: pageSize,
    offset,
  }
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ['issues', filters],
    queryFn: ({ signal }) => listIssues(filters, signal),
  })
  const hasFilters = Boolean(title || filters.status.length || filters.priority.length || filters.type.length)
  const searchKey = params.toString()
  const listPath = searchKey ? `/issues?${searchKey}` : '/issues'

  function applyFilters(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const next = new URLSearchParams()
    if (project) next.set('project', project)
    const query = String(values.get('q') ?? '').trim()
    if (query) next.set('q', query)
    for (const { name } of filterGroups) {
      for (const value of values.getAll(name)) next.append(name, String(value))
    }
    setParams(next)
  }

  function goToPage(nextOffset: number) {
    const next = new URLSearchParams(params)
    if (nextOffset) next.set('offset', String(nextOffset))
    else next.delete('offset')
    setParams(next)
  }

  if (project && error instanceof ApiError && error.status === 404) return (
    <>
      <WorkError error={error} fallback="Unable to load project issues." />
      <Link to="/projects">Back to projects</Link>
    </>
  )

  return (
    <>
      <nav className="work-breadcrumb" aria-label="Breadcrumb">
        {project ? <Link to="/projects">Projects</Link> : <span>Workspace</span>}
        <span aria-hidden="true">/</span>
        <span aria-current="page">{projectInfo?.name ?? 'Issues'}</span>
      </nav>
      <div className="work-heading">
        <div className="work-project-title">
          {projectInfo && <ProjectMark projectKey={projectInfo.key} />}
          <div>
            {projectInfo && <p className="work-key">{projectInfo.key}</p>}
            <h1>{projectInfo?.name ?? (project ? 'Project issues' : 'Issues')}</h1>
          </div>
        </div>
        {project ? (
          <div className="work-actions">
            <Link className="work-secondary" to={`/backlog?project=${encodeURIComponent(project)}`}>Backlog</Link>
            <Link className="work-secondary" to={`/board?project=${encodeURIComponent(project)}`}>Sprint board</Link>
            <Link className="work-secondary" to={`/projects/${encodeURIComponent(project)}/members`}>Members</Link>
            <Link className="work-secondary" to="/issues">View all issues</Link>
            <Link className="work-primary" to={`/projects/${encodeURIComponent(project)}/issues/new`} state={{ listPath }}>
              <span aria-hidden="true">＋</span> Create issue
            </Link>
          </div>
        ) : <Link to="/projects">Choose a project to create an issue</Link>}
      </div>
      <form className="work-form work-filter-form" onSubmit={applyFilters} key={searchKey}>
        <label className="work-title-search">Search titles
          <input name="q" type="search" placeholder="Search by issue title" defaultValue={title} />
        </label>
        <div className="work-filters">
          {filterGroups.map(({ name, label, options }) => (
            <fieldset key={name}>
              <legend>{label}</legend>
              {Object.entries(options).map(([value, text]) => (
                <label key={value} className="work-filter-option">
                  <input name={name} type="checkbox" value={value} defaultChecked={params.getAll(name).includes(value)} />
                  {text}
                </label>
              ))}
            </fieldset>
          ))}
        </div>
        <div className="work-actions">
          <button className="work-primary">Apply filters</button>
          <Link className="work-secondary" to={project ? `/issues?project=${encodeURIComponent(project)}` : '/issues'} onClick={(event) => {
            const form = event.currentTarget.closest('form')
            form?.reset()
          }}>Clear filters</Link>
        </div>
      </form>
      {isPending && <p className="work-panel work-state work-results" role="status">Loading issues…</p>}
      {error && <WorkError error={error} fallback="Unable to load issues." retry={() => void refetch()} />}
      {data && (
        <section className="work-panel work-results work-issue-results" aria-label="Issue results">
          {data.items.length === 0 ? (
            <div className="work-state">
              <h2>No issues found.</h2>
              {hasFilters && <p>Try a different title or clear the active filters.</p>}
            </div>
          ) : (
            <div className="work-table">
              <table role="table" aria-label="Issues">
                <thead role="rowgroup"><tr role="row">
                  <th scope="col" role="columnheader">Issue</th>
                  <th scope="col" role="columnheader">Type</th>
                  <th scope="col" role="columnheader">Status</th>
                  <th scope="col" role="columnheader">Priority</th>
                </tr></thead>
                <tbody role="rowgroup">
                  {data.items.map((issue) => (
                    <tr role="row" key={issue.id}>
                      <td role="cell">
                        <Link className="work-issue-title" to={`/issues/${issue.id}`} state={{ listPath }}>
                          <span className="work-key">{issue.key}</span> {issue.title}
                        </Link>
                      </td>
                      <td role="cell"><IssueTypeBadge type={issue.type} /></td>
                      <td role="cell"><IssueStatusBadge status={issue.status} /></td>
                      <td role="cell"><IssuePriorityBadge priority={issue.priority} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <nav className="work-pagination" aria-label="Issue pages">
            <button type="button" disabled={data.offset === 0} onClick={() => goToPage(Math.max(0, data.offset - data.limit))}>
              Previous
            </button>
            <span>{data.items.length ? `${data.offset + 1}–${data.offset + data.items.length} of ${data.total}` : `0 shown of ${data.total}`}</span>
            <button type="button" disabled={data.offset + data.limit >= data.total} onClick={() => goToPage(data.offset + data.limit)}>
              Next
            </button>
          </nav>
        </section>
      )}
    </>
  )
}

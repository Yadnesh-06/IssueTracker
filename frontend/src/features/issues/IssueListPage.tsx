import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { type SubmitEvent } from 'react'
import { issuePriorities, issueStatuses, issueTypes, listIssues } from '../../api/issues'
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

  return (
    <>
      <div className="work-heading">
        <div>
          <h1>{project ? 'Project issues' : 'Issues'}</h1>
          {project && <Link to="/issues">View all issues</Link>}
        </div>
        {project ? (
          <Link className="work-primary" to={`/projects/${encodeURIComponent(project)}/issues/new`} state={{ listPath }}>
            Create issue
          </Link>
        ) : <Link to="/projects">Choose a project to create an issue</Link>}
      </div>
      <form className="work-form" onSubmit={applyFilters} key={searchKey}>
        <label>Search titles<input name="q" type="search" defaultValue={title} /></label>
        <div className="work-filters">
          {filterGroups.map(({ name, label, options }) => (
            <fieldset key={name}>
              <legend>{label}</legend>
              {Object.entries(options).map(([value, text]) => (
                <label key={value}>
                  <input name={name} type="checkbox" value={value} defaultChecked={params.getAll(name).includes(value)} />
                  {text}
                </label>
              ))}
            </fieldset>
          ))}
        </div>
        <div className="work-actions">
          <button className="work-primary">Apply filters</button>
          <Link to={project ? `/issues?project=${encodeURIComponent(project)}` : '/issues'} onClick={(event) => {
            const form = event.currentTarget.closest('form')
            form?.reset()
          }}>Clear filters</Link>
        </div>
      </form>
      {isPending && <p role="status">Loading issues…</p>}
      {error && <WorkError error={error} fallback="Unable to load issues." retry={() => void refetch()} />}
      {data && (
        <section className="work-panel work-results">
          {data.items.length === 0 ? <p>No issues found.</p> : (
            <div className="work-table">
              <table>
                <thead><tr><th scope="col">Issue</th><th scope="col">Type</th><th scope="col">Status</th><th scope="col">Priority</th></tr></thead>
                <tbody>
                  {data.items.map((issue) => (
                    <tr key={issue.id}>
                      <td>
                        <Link to={`/issues/${issue.id}`} state={{ listPath }}>
                          <span className="work-key">{issue.key}</span> {issue.title}
                        </Link>
                      </td>
                      <td>{issueTypes[issue.type]}</td>
                      <td>{issueStatuses[issue.status]}</td>
                      <td>{issuePriorities[issue.priority]}</td>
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

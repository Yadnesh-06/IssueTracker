import { ApiError } from '../../api/ApiError'
import { useState, type SubmitEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import {
  createIssue, issuePriorities, issueStatuses, issueTypes, updateIssue,
  type IssueDetail, type IssueFields, type IssuePatch,
} from '../../api/issues'
import type { Project } from '../../api/projects'
import { ProjectMark } from '../../components/ProjectMark'
import { WorkError } from '../../components/WorkError'
import { IssueAssignee } from './IssueAssignee'
import { issueDetailQuery } from './issueDetailQuery'

function projectIssuesPath(projectId: string) {
  return `/issues?project=${encodeURIComponent(projectId)}`
}

function options(values: Record<string, string>) {
  return Object.entries(values).map(([value, label]) => <option key={value} value={value}>{label}</option>)
}

function IssueForm({ projectId, issue, listPath }: { projectId: string; issue?: IssueDetail; listPath: string }) {
  const navigate = useNavigate()
  const project = useOutletContext<{ project?: Project } | null>()?.project
  const queryClient = useQueryClient()
  const [initial] = useState(() => ({
    title: (issue?.title ?? '').replace(/[\r\n]/g, ''),
    type: issue?.type ?? 'task',
    description: (issue?.description ?? '').replace(/\r\n?/g, '\n'),
    priority: issue?.priority ?? 'none',
    status: issue?.status ?? 'todo',
    labels: (issue?.labels.join('\n') ?? '').replace(/\r\n?/g, '\n'),
    story_points: issue?.story_points ?? '',
    start_date: issue?.start_date ?? '',
    due_date: issue?.due_date ?? '',
  }))
  const [assignee, setAssignee] = useState<string | null>(issue?.assignee_id ?? null)
  const [validation, setValidation] = useState<{ field: 'title' | 'dates'; message: string }>()
  const mutation = useMutation({
    mutationFn: async (changes: IssuePatch & { parent_id?: string }) => {
      if (issue) {
        const updated = await updateIssue(issue.id, changes)
        await queryClient.cancelQueries({ queryKey: ['issue', updated.id], exact: true })
        queryClient.setQueryData(['issue', updated.id], updated)
        return updated
      }
      if (!changes.title || !changes.type) throw new Error('Missing required issue fields')
      return createIssue({
        ...changes, project_id: projectId, title: changes.title, type: changes.type,
      })
    },
    onSuccess: ({ id, parent_id }) => {
      void queryClient.invalidateQueries({ queryKey: ['issues'] })
      if (parent_id) {
        void queryClient.invalidateQueries({ queryKey: ['issue', parent_id], exact: true })
      }
      navigate(`/issues/${id}`, {
        replace: true,
        state: { listPath: issue ? listPath : projectIssuesPath(projectId) },
      })
    },
  })
  const cancelPath = issue ? `/issues/${issue.id}` : listPath

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mutation.isPending) return
    mutation.reset()
    setValidation(undefined)

    const form = new FormData(event.currentTarget)
    const value = (field: string) => String(form.get(field) ?? '')
    const title = value('title')
    const start = value('start_date')
    const due = value('due_date')
    const points = value('story_points')
    const titleLength = [...title].length

    if (titleLength < 1 || titleLength > 200) {
      setValidation({ field: 'title', message: 'Enter a title with 1–200 characters.' })
      event.currentTarget.querySelector<HTMLInputElement>('[name="title"]')?.focus()
      return
    }
    if (start && due && start > due) {
      setValidation({ field: 'dates', message: 'Start date cannot be after due date.' })
      event.currentTarget.querySelector<HTMLInputElement>('[name="due_date"]')?.focus()
      return
    }

    const changes: IssuePatch & { parent_id?: string } = {}
    if (!issue || title !== initial.title) changes.title = title
    const type = value('type') as IssueFields['type']
    if (!issue || type !== initial.type) changes.type = type
    const status = value('status') as IssueDetail['status']
    if (issue && status !== initial.status) changes.status = status
    const priority = value('priority') as IssueFields['priority']
    if (priority !== initial.priority) changes.priority = priority
    const description = value('description')
    if (description !== initial.description) changes.description = description || null
    if (assignee !== (issue?.assignee_id ?? null)) changes.assignee_id = assignee
    const labels = value('labels')
    if (labels !== initial.labels) {
      changes.labels = labels.split('\n').map((label) => label.trim()).filter(Boolean)
    }
    if (points !== initial.story_points) changes.story_points = points || null
    if (start !== initial.start_date) changes.start_date = start || null
    if (due !== initial.due_date) changes.due_date = due || null
    const parent = value('parent_id').trim()
    if (!issue && parent) changes.parent_id = parent

    if (issue && Object.keys(changes).length === 0) {
      navigate(cancelPath, { replace: true, state: { listPath } })
      return
    }
    mutation.mutate(changes)
  }

  const projectKey = project?.key ?? issue?.key.split('-')[0]
  const dateError = validation?.field === 'dates'
  const titleError = validation?.field === 'title'

  return (
    <div className="work-editor">
      <nav className="work-breadcrumb" aria-label="Breadcrumb">
        <Link to="/projects">Projects</Link><span aria-hidden="true">/</span>
        <Link to={listPath}>{project?.name ?? 'Project issues'}</Link>
        {issue && <><span aria-hidden="true">/</span><Link to={cancelPath} state={{ listPath }}>{issue.key}</Link></>}
      </nav>
      <div className="work-heading">
        <div>
          <h1>{issue ? 'Edit issue' : 'Create issue'}</h1>
          {issue && <p className="work-heading-description">{issue.title}</p>}
        </div>
      </div>
      <form className="work-form work-editor-form" onSubmit={submit}>
        {projectKey && (
          <div className="work-editor-project">
            <ProjectMark projectKey={projectKey} />
            <div><p className="work-field-help">Project</p><strong>{project?.name ?? projectKey}</strong></div>
          </div>
        )}
        <fieldset disabled={mutation.isPending} className="work-editor-fields">
          <section aria-labelledby="issue-summary-heading">
            <h2 id="issue-summary-heading">Summary</h2>
            <div className="work-editor-stack">
              <label>Title
                <input name="title" required defaultValue={initial.title} placeholder="What needs to be done?"
                  aria-invalid={titleError} aria-describedby={titleError ? 'issue-title-error' : undefined} />
              </label>
              {titleError && <p role="alert" id="issue-title-error" className="work-error">{validation.message}</p>}
              <label>Description
                <textarea name="description" rows={5} defaultValue={initial.description} placeholder="Add context for this issue" />
              </label>
            </div>
          </section>
          <section aria-labelledby="issue-fields-heading">
            <h2 id="issue-fields-heading">Issue details</h2>
            <div className="work-form-grid">
              <label>Type<select name="type" defaultValue={initial.type}>{options(issueTypes)}</select></label>
              {issue && <label>Status<select name="status" defaultValue={initial.status}>{options(issueStatuses)}</select></label>}
              <label>Priority<select name="priority" defaultValue={initial.priority}>{options(issuePriorities)}</select></label>
              <IssueAssignee projectId={projectId} value={assignee} onChange={setAssignee} />
              {!issue && <label>Parent issue ID<input name="parent_id" /></label>}
              <label>Story points<input name="story_points" type="number" min="0" max="9999.9" step="any" defaultValue={initial.story_points} /></label>
              <label>Start date
                <input name="start_date" type="date" defaultValue={initial.start_date}
                  aria-invalid={dateError} aria-describedby={dateError ? 'issue-date-error' : undefined} />
              </label>
              <label>Due date
                <input name="due_date" type="date" defaultValue={initial.due_date}
                  aria-invalid={dateError} aria-describedby={dateError ? 'issue-date-error' : undefined} />
              </label>
            </div>
            {dateError && <p role="alert" id="issue-date-error" className="work-error">{validation.message}</p>}
            <label className="work-editor-labels">Labels (one per line)
              <textarea name="labels" rows={3} defaultValue={initial.labels} />
            </label>
          </section>
        </fieldset>
        {mutation.isError && (
          <div className="work-editor-error"><WorkError error={mutation.error} fallback="Unable to save the issue." /></div>
        )}
        <div className="work-actions work-editor-actions">
          <Link className="work-secondary" to={cancelPath} state={{ listPath }}>Cancel</Link>
          <button className="work-primary" disabled={mutation.isPending}>
            {mutation.isPending ? 'Saving…' : issue ? 'Save changes' : 'Create issue'}
          </button>
        </div>
      </form>
    </div>
  )
}

export function CreateIssuePage() {
  const { projectId = '' } = useParams()
  const { state } = useLocation()
  return <IssueForm key={projectId} projectId={projectId} listPath={state?.listPath ?? projectIssuesPath(projectId)} />
}

export function EditIssuePage() {
  const { issueId = '' } = useParams()
  const { state } = useLocation()
  const { data: issue, isPending, error, refetch } = useQuery(issueDetailQuery(issueId))
  if (isPending) return <p className="work-panel work-state" role="status">Loading issue…</p>
  if (!issue || (error instanceof ApiError && error.status === 404)) return (
    <>
      <Link to={state?.listPath ?? '/issues'}>Back to issues</Link>
      <WorkError error={error} fallback="Unable to load the issue." retry={() => void refetch()} />
    </>
  )
  return <IssueForm key={issue.id} issue={issue} projectId={issue.project_id} listPath={state?.listPath ?? projectIssuesPath(issue.project_id)} />
}

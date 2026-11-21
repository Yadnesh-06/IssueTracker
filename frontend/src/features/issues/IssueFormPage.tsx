import { useState, type SubmitEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  createIssue, issuePriorities, issueStatuses, issueTypes, updateIssue,
  type IssueDetail, type IssueFields, type IssuePatch,
} from '../../api/issues'
import { WorkError } from '../../components/WorkError'
import { issueDetailQuery } from './issueDetailQuery'

function projectIssuesPath(projectId: string) {
  return `/issues?project=${encodeURIComponent(projectId)}`
}

function options(values: Record<string, string>) {
  return Object.entries(values).map(([value, label]) => <option key={value} value={value}>{label}</option>)
}

function IssueForm({ projectId, issue, listPath }: { projectId: string; issue?: IssueDetail; listPath: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [initial] = useState(() => ({
    title: (issue?.title ?? '').replace(/[\r\n]/g, ''),
    type: issue?.type ?? 'task',
    description: (issue?.description ?? '').replace(/\r\n?/g, '\n'),
    priority: issue?.priority ?? 'none',
    status: issue?.status ?? 'todo',
    assignee_id: issue?.assignee_id ?? '',
    labels: (issue?.labels.join('\n') ?? '').replace(/\r\n?/g, '\n'),
    story_points: issue?.story_points ?? '',
    start_date: issue?.start_date ?? '',
    due_date: issue?.due_date ?? '',
  }))
  const [validation, setValidation] = useState('')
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
    setValidation('')

    const form = new FormData(event.currentTarget)
    const value = (field: string) => String(form.get(field) ?? '')
    const title = value('title')
    const start = value('start_date')
    const due = value('due_date')
    const points = value('story_points')
    const titleLength = [...title].length

    if (titleLength < 1 || titleLength > 200) {
      setValidation('Enter a title with 1–200 characters.')
      return
    }
    if (start && due && start > due) {
      setValidation('Start date cannot be after due date.')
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
    const assignee = value('assignee_id').trim()
    if (assignee !== initial.assignee_id) changes.assignee_id = assignee || null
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

  return (
    <>
      <div className="work-heading">
        <div>
          {issue && <p className="work-key">{issue.key}</p>}
          <h1>{issue ? 'Edit issue' : 'Create issue'}</h1>
        </div>
      </div>
      <form className="work-form" onSubmit={submit}>
        <fieldset disabled={mutation.isPending}>
          <label>Title<input name="title" required defaultValue={initial.title} /></label>
          <label>Description<textarea name="description" rows={5} defaultValue={initial.description} /></label>
          <div className="work-form-grid">
            <label>Type<select name="type" defaultValue={initial.type}>{options(issueTypes)}</select></label>
            {issue && <label>Status<select name="status" defaultValue={initial.status}>{options(issueStatuses)}</select></label>}
            <label>Priority<select name="priority" defaultValue={initial.priority}>{options(issuePriorities)}</select></label>
            <label>Assignee user ID<input name="assignee_id" defaultValue={initial.assignee_id} /></label>
            {!issue && <label>Parent issue ID<input name="parent_id" /></label>}
            <label>Story points<input name="story_points" type="number" min="0" max="9999.9" step="any" defaultValue={initial.story_points} /></label>
            <label>Start date<input name="start_date" type="date" defaultValue={initial.start_date} /></label>
            <label>Due date<input name="due_date" type="date" defaultValue={initial.due_date} /></label>
          </div>
          <label>Labels (one per line)<textarea name="labels" rows={3} defaultValue={initial.labels} /></label>
        </fieldset>
        {validation && <p role="alert" className="work-error">{validation}</p>}
        {mutation.isError && <WorkError error={mutation.error} fallback="Unable to save the issue." />}
        <div className="work-actions">
          <button className="work-primary" disabled={mutation.isPending}>
            {mutation.isPending ? 'Saving…' : issue ? 'Save changes' : 'Create issue'}
          </button>
          <Link to={cancelPath} state={{ listPath }}>Cancel</Link>
        </div>
      </form>
    </>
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
  if (isPending) return <p role="status">Loading issue…</p>
  if (!issue) return (
    <>
      <Link to={state?.listPath ?? '/issues'}>Back to issues</Link>
      <WorkError error={error} fallback="Unable to load the issue." retry={() => void refetch()} />
    </>
  )
  return <IssueForm key={issue.id} issue={issue} projectId={issue.project_id} listPath={state?.listPath ?? projectIssuesPath(issue.project_id)} />
}

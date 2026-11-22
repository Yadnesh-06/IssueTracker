import { useContext, useEffect, useRef, useState, type SubmitEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import {
  createIssue,
  createIssueLink,
  deleteIssue,
  deleteIssueLink,
  getProjectIssues,
  issueAssignmentPriorities,
  issueTypes,
  updateIssue,
  type IssueDetail as Issue,
  type IssueAssignmentPriority,
  type IssueType,
} from '../../api/issues'
import { IssueAssignee } from './IssueAssignee'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { ActivityTimeline } from './ActivityTimeline'
import { refreshIssueActivityAfterIssueUpdate } from './activityRefresh'

import { ApiError } from '../../api/ApiError'
import { AuthContext } from '../../auth/authContextValue'
import { WorkError } from '../../components/WorkError'
import { IssuePriorityBadge, IssueStatusBadge, IssueTypeBadge } from './IssueBadges'
import { issueDetailQuery } from './issueDetailQuery'
import { MarkdownContent } from './MarkdownContent'

export function IssueDetailPage() {
  const { issueId = '', projectId } = useParams()
  const { state } = useLocation()
  const { data: issue, isFetchedAfterMount, error, refetch } = useQuery(issueDetailQuery(issueId))
  const projectPath = issue && isFetchedAfterMount && !error
    ? `/issues?project=${encodeURIComponent(issue.project_id)}`
    : '/issues'
  const backlogPath = projectId ? `/projects/${encodeURIComponent(projectId)}/backlog` : undefined
  const listPath = state?.listPath ?? backlogPath ?? projectPath

  if (!isFetchedAfterMount && !error) return <p className="work-panel work-state" role="status">Loading issue…</p>
  const notFound = error instanceof ApiError && error.status === 404
  if (!issue || error) {
    return (
      <>
        <nav className="work-breadcrumb" aria-label="Breadcrumb"><Link to={listPath}>Back to issues</Link></nav>
        <div className="work-heading"><h1>{notFound ? 'Issue not found' : 'Unable to load issue'}</h1></div>
        {notFound && <p className="work-panel work-state">This issue could not be found.</p>}
        {!notFound && <WorkError error={error} fallback="Try loading the issue again." retry={() => void refetch()} />}
      </>
    )
  }

  return <IssueDetail key={issue.id} issue={issue} listPath={listPath} projectPath={projectPath} />
}

function DeleteIssueDialog({ issue, projectPath, close }: {
  issue: Issue
  projectPath: string
  close: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const submitting = useRef(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const mutation = useMutation({
    mutationFn: () => deleteIssue(issue.id),
    onSuccess: async () => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: ['issue'] }),
        queryClient.cancelQueries({ queryKey: ['issues'] }),
      ])
      navigate(projectPath, { replace: true })
      queryClient.removeQueries({ queryKey: ['issue', issue.id], exact: true })
      queryClient.removeQueries({ queryKey: ['issues'] })
      void queryClient.invalidateQueries({ queryKey: ['issue'], refetchType: 'none' })
      void queryClient.invalidateQueries({ queryKey: ['project-status-board', issue.project_id] })
    },
    onSettled: () => { submitting.current = false },
  })

  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal()
  }, [])

  function dismiss() {
    if (submitting.current) return
    dialog.current?.close()
    close()
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting.current) return
    submitting.current = true
    mutation.mutate()
  }

  const errorMessage = mutation.error instanceof ApiError && mutation.error.status === 403
    ? 'Only the issue reporter can delete this issue.'
    : mutation.error instanceof ApiError && mutation.error.status === 409
      ? 'Issues with subtasks cannot be deleted. Remove the subtasks first.'
      : 'Unable to delete the issue. Please try again.'

  return (
    <dialog ref={dialog} className="work-dialog" aria-labelledby="delete-issue-title"
      aria-describedby="delete-issue-description" onCancel={(event) => {
        event.preventDefault()
        dismiss()
      }}>
      <div className="work-dialog-heading"><h2 id="delete-issue-title">Delete Issue</h2></div>
      <form className="work-form" onSubmit={submit}>
        <div className="work-dialog-body">
          <p id="delete-issue-description">
            Permanently delete {issue.key}? Its comments, worklogs, activity history, and issue links will also be removed.
          </p>
          {mutation.isError && <p className="work-error" role="alert">{errorMessage}</p>}
        </div>
        <div className="work-actions work-dialog-actions">
          <button type="button" disabled={mutation.isPending} onClick={dismiss} autoFocus>Cancel</button>
          <button className="work-primary" type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? 'Deleting…' : 'Delete Issue'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

function IssueDetail({ issue, listPath, projectPath }: {
  issue: Issue
  listPath: string
  projectPath: string
}) {
  const auth = useContext(AuthContext)
  const queryClient = useQueryClient()
  const issueId = issue.id
  const issueLinks = issue.issue_links ?? []
  const projectId = issue.project_id
  const deleteTrigger = useRef<HTMLButtonElement>(null)
  const [deleteOpen, setDeleteOpen] = useState(false)

  const issuesQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: 'all' }],
    queryFn: () => getProjectIssues({ projectId }),
  })

  const [storyPoints, setStoryPoints] = useState(issue.story_points?.toString() ?? '')
  const [startDate, setStartDate] = useState(issue.start_date ?? '')
  const [dueDate, setDueDate] = useState(issue.due_date ?? '')
  const [selectedLabels, setSelectedLabels] = useState(issue.labels)
  const [labelInput, setLabelInput] = useState('')
  const [subtaskTitle, setSubtaskTitle] = useState('')
  const [subtaskDescription, setSubtaskDescription] = useState('')
  const [subtaskType, setSubtaskType] = useState<IssueType | ''>('')
  const [subtaskPriority, setSubtaskPriority] = useState<IssueAssignmentPriority | ''>('')
  const [subtaskAssigneeId, setSubtaskAssigneeId] = useState<string | null>(null)
  const [createSubtaskOpen, setCreateSubtaskOpen] = useState(false)
  const assignees = useAssigneeNames([
    ...(issue.assignee_id ? [issue.assignee_id] : []),
    ...issue.subtasks.map((item) => item.assignee_id).filter((id): id is string => Boolean(id)),
  ])
  const [linkedIssueId, setLinkedIssueId] = useState('')
  const [linkType, setLinkType] = useState<'blocks' | 'relates_to' | 'duplicates'>('relates_to')
  const [mutationError, setError] = useState('')

  const addLabel = (value: string) => {
    const label = value.trim().toLowerCase()
    if (!label) return

    if (label.length > 30) {
      setError('Labels must be between 1 and 30 characters.')
      return
    }

    if (selectedLabels.includes(label)) {
      setLabelInput('')
      return
    }

    if (selectedLabels.length >= 10) {
      setError('At most 10 labels are allowed.')
      return
    }

    setSelectedLabels((current) => [...current, label].sort())
    setLabelInput('')
    setError('')
  }

  const refreshIssue = async () => {
    if (auth?.isAuthenticated) refreshIssueActivityAfterIssueUpdate(queryClient, issueId)
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['issue', issueId] }),
      queryClient.invalidateQueries({ queryKey: ['issues'] }),
      queryClient.invalidateQueries({ queryKey: ['project-status-board', projectId] }),
    ])
  }

  const updateMutation = useMutation({
    mutationFn: () => {
      const points = storyPoints.trim() === '' ? null : Number(storyPoints)

      if (points !== null && (!Number.isFinite(points) || points < 0 || points > 9999.9)) {
        throw new Error('Story points must be between 0 and 9999.9.')
      }

      if (startDate && dueDate && startDate > dueDate) {
        throw new Error('Start date cannot be after due date.')
      }

      const normalizedLabels = [...new Set(
        selectedLabels.map((label) => label.trim().toLowerCase()),
      )].sort()

      if (normalizedLabels.length > 10) {
        throw new Error('At most 10 labels are allowed.')
      }

      if (normalizedLabels.some((label) => !label || label.length > 30)) {
        throw new Error('Labels must be between 1 and 30 characters.')
      }

      return updateIssue(issueId, {
        story_points: points,
        start_date: startDate || null,
        due_date: dueDate || null,
        labels: normalizedLabels,
      })
    },
    onSuccess: async (updated) => {
      setStoryPoints(updated.story_points?.toString() ?? '')
      setStartDate(updated.start_date ?? '')
      setDueDate(updated.due_date ?? '')
      setSelectedLabels(updated.labels)
      setLabelInput('')
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  const linkMutation = useMutation({
    mutationFn: () => {
      if (!linkedIssueId) throw new Error('Select an issue to link.')
      if (linkedIssueId === issueId) throw new Error('An issue cannot link to itself.')
      return createIssueLink(issueId, linkedIssueId, linkType)
    },
    onSuccess: async () => {
      setLinkedIssueId('')
      setError('')
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  const unlinkMutation = useMutation({
    mutationFn: (linkedId: string) => deleteIssueLink(issueId, linkedId),
    onSuccess: refreshIssue,
    onError: (err: Error) => setError(err.message),
  })

  const subtaskMutation = useMutation({
    mutationFn: () => {
      if (!subtaskTitle.trim() || !subtaskDescription.trim() || !subtaskType || !subtaskPriority) {
        throw new Error('Enter a subtask title and description, then select a type and priority.')
      }

      return createIssue({
        project_id: issue.project_id,
        parent_id: issue.id,
        type: subtaskType,
        title: subtaskTitle.trim(),
        description: subtaskDescription,
        priority: subtaskPriority,
        assignee_id: subtaskAssigneeId,
      })
    },
    onSuccess: async () => {
      setSubtaskTitle('')
      setSubtaskDescription('')
      setSubtaskType('')
      setSubtaskPriority('')
      setSubtaskAssigneeId(null)
      setCreateSubtaskOpen(false)
      setError('')
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  const availableLabels = [...new Set(
    (issuesQuery.data ?? []).flatMap((item) => item.labels),
  )]

  const details = [
    ['Assignee', assignees.nameOf(issue.assignee_id) ?? issue.assignee_id ?? 'Unassigned'],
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
        <div className="work-actions">
          <Link className="work-primary" to={`/issues/${encodeURIComponent(issue.id)}/edit`} state={{ listPath }}>Edit issue</Link>
          {auth?.isAuthenticated && auth.user?.id === issue.reporter_id && (
            <button ref={deleteTrigger} type="button" className="work-secondary" onClick={() => setDeleteOpen(true)}>
              Delete Issue
            </button>
          )}
        </div>
      </div>
      {deleteOpen && <DeleteIssueDialog issue={issue} projectPath={projectPath} close={() => {
        setDeleteOpen(false)
        deleteTrigger.current?.focus()
      }} />}
      <div className="work-detail">
        <div className="work-detail-main">
          <section className="work-panel">
            <h2>Description</h2>
            {issue.description
              ? <div className="work-description"><MarkdownContent source={issue.description} /></div>
              : <p className="work-muted">No description.</p>}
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
                    <IssueTypeBadge type={subtask.type} />
                    <IssueStatusBadge status={subtask.status} />
                    {subtask.priority && <IssuePriorityBadge priority={subtask.priority} />}
                    <span>{assignees.nameOf(subtask.assignee_id) ?? subtask.assignee_id ?? 'Unassigned'}</span>
                  </li>
                ))}
              </ul>
            )}
            <button type="button" onClick={() => setCreateSubtaskOpen((open) => !open)}>
              {createSubtaskOpen ? 'Cancel' : 'Add subtask'}
            </button>
            {createSubtaskOpen && (
              <form className="work-form work-editor-stack" onSubmit={(event) => {
                event.preventDefault()
                setError('')
                subtaskMutation.mutate()
              }}>
                <label htmlFor="subtask-title">Summary</label>
                <input
                  id="subtask-title"
                  required
                  value={subtaskTitle}
                  maxLength={200}
                  onChange={(event) => setSubtaskTitle(event.target.value)}
                  placeholder="Enter subtask title"
                />
                <label htmlFor="subtask-description">Description</label>
                <textarea id="subtask-description" required value={subtaskDescription}
                  onChange={(event) => setSubtaskDescription(event.target.value)} />
                <label htmlFor="subtask-type">Type</label>
                <select id="subtask-type" required value={subtaskType}
                  onChange={(event) => setSubtaskType(event.target.value as IssueType | '')}>
                  <option value="" disabled>Select type</option>
                  {Object.entries(issueTypes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
                <label htmlFor="subtask-priority">Priority</label>
                <select id="subtask-priority" required value={subtaskPriority}
                  onChange={(event) => setSubtaskPriority(event.target.value as IssueAssignmentPriority | '')}>
                  <option value="" disabled>Select priority</option>
                  {Object.entries(issueAssignmentPriorities).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
                <IssueAssignee projectId={issue.project_id} value={subtaskAssigneeId} onChange={setSubtaskAssigneeId} />
                <button type="submit" disabled={subtaskMutation.isPending}>
                  {subtaskMutation.isPending ? 'Creating...' : 'Create subtask'}
                </button>
              </form>
            )}
          </section>
          <section className="work-panel">
            <h2>Advanced fields</h2>

            <form className="work-form work-editor-stack" onSubmit={(event) => {
              event.preventDefault()
              setError('')
              updateMutation.mutate()
            }}>
              <div>
                <label htmlFor="story-points">Story points</label>
                <input
                  id="story-points"
                  type="number"
                  min="0"
                  max="9999.9"
                  step="0.1"
                  value={storyPoints}
                  onChange={(event) => setStoryPoints(event.target.value)}
                />
              </div>

              <div>
                <label htmlFor="start-date">Start date</label>
                <input
                  id="start-date"
                  type="date"
                  value={startDate}
                  max={dueDate || undefined}
                  onChange={(event) => setStartDate(event.target.value)}
                />
              </div>

              <div>
                <label htmlFor="due-date">Due date</label>
                <input
                  id="due-date"
                  type="date"
                  value={dueDate}
                  min={startDate || undefined}
                  onChange={(event) => setDueDate(event.target.value)}
                />
              </div>

              <div className="issue-label-editor">
                <label htmlFor="issue-label-input">Labels</label>
                <div className="issue-label-chips">
                  {selectedLabels.map((label) => (
                    <span className="issue-label-chip" key={label}>
                      {label}
                      <button
                        type="button"
                        aria-label={`Remove label ${label}`}
                        onClick={() => setSelectedLabels((current) => current.filter((item) => item !== label))}
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>
                <div className="issue-label-input-row">
                  <input
                    id="issue-label-input"
                    list="available-labels"
                    value={labelInput}
                    maxLength={30}
                    onChange={(event) => setLabelInput(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ',') {
                        event.preventDefault()
                        addLabel(labelInput)
                      }
                    }}
                    placeholder="Search or enter a label"
                  />
                  <button
                    type="button"
                    onClick={() => addLabel(labelInput)}
                    disabled={!labelInput.trim() || selectedLabels.length >= 10}
                  >
                    Add label
                  </button>
                </div>
                <datalist id="available-labels">
                  {availableLabels
                    .filter((label) => !selectedLabels.includes(label))
                    .map((label) => (
                      <option key={label} value={label} />
                    ))}
                </datalist>
                <small>{selectedLabels.length}/10 labels. Each label can contain up to 30 characters.</small>
              </div>

              <button className="work-primary" type="submit" disabled={updateMutation.isPending}>
                {updateMutation.isPending ? 'Saving...' : 'Save changes'}
              </button>
            </form>
          </section>
          <section className="work-panel">
            <h2>Related issues ({issueLinks.length})</h2>
            {issueLinks.length > 0 ? (
              <ul>
                {issueLinks.map((linkedIssue) => (
                  <li key={linkedIssue.linked_issue_id}>
                    <Link to={`/issues/${encodeURIComponent(linkedIssue.linked_issue_id)}`} state={{ listPath }}>{linkedIssue.linked_issue_key}</Link>
                    {' — '}
                    {linkedIssue.linked_issue_title}
                    {' ('}{linkedIssue.link_type.replaceAll('_', ' ')}{') '}
                    <button
                      type="button"
                      onClick={() => unlinkMutation.mutate(linkedIssue.linked_issue_id)}
                      disabled={unlinkMutation.isPending}
                    >
                      Remove link
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No related issues.</p>
            )}

            <form className="work-form work-editor-stack" onSubmit={(event) => {
              event.preventDefault()
              setError('')
              linkMutation.mutate()
            }}>
              <label htmlFor="linked-issue">Select issue</label>
              <select
                id="linked-issue"
                value={linkedIssueId}
                onChange={(event) => setLinkedIssueId(event.target.value)}
              >
                <option value="">Choose an issue</option>
                {(issuesQuery.data ?? [])
                  .filter((item) => item.id !== issue.id)
                  .filter((item) => !issueLinks.some((link) => link.linked_issue_id === item.id))
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.key} — {item.title}
                    </option>
                  ))}
              </select>

              <label htmlFor="issue-link-type">Relationship</label>
              <select
                id="issue-link-type"
                value={linkType}
                onChange={(event) => setLinkType(event.target.value as typeof linkType)}
              >
                <option value="relates_to">Relates to</option>
                <option value="blocks">Blocks</option>
                <option value="duplicates">Duplicates</option>
              </select>

              <button type="submit" disabled={!linkedIssueId || linkMutation.isPending}>
                {linkMutation.isPending ? 'Adding...' : 'Add related issue'}
              </button>
            </form>
            {issuesQuery.isError && (
              <WorkError error={issuesQuery.error} fallback="Unable to load related issue choices." retry={() => void issuesQuery.refetch()} />
            )}
          </section>
          {mutationError && <p className="work-error" role="alert">{mutationError}</p>}
          {updateMutation.isSuccess && <p role="status">Issue updated successfully.</p>}
          {subtaskMutation.isSuccess && <p role="status">Subtask created successfully.</p>}
          {auth?.isAuthenticated && <ActivityTimeline key={issue.id} issueId={issue.id} />}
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

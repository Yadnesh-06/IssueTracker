import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { useState, type FormEvent } from 'react'

import {
  createIssue,
  getIssueDetails,
  updateIssueDates,
  updateIssueStoryPoints,
  type IssuePriority,
  type IssueStatus,
  type IssueType,
} from '../../api/issues'
import { NotificationBell } from '../../components/NotificationBell'
import { useUsers } from '../../hooks/useUsers'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { ActivityTimeline } from './ActivityTimeline'
import { refreshIssueActivityAfterIssueUpdate } from './activityRefresh'

const statusNames: Record<IssueStatus, string> = {
  todo: 'To Do',
  in_progress: 'In Progress',
  in_review: 'In Review',
  done: 'Done',
}

const issueTypeNames: Record<IssueType, string> = {
  task: 'Task',
  story: 'Story',
  bug: 'Bug',
}

const priorityNames: Record<IssuePriority, string> = {
  none: 'None',
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

export function IssueDetailPage() {
  const { issueId } = useParams()
  const queryClient = useQueryClient()
  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [subtaskType, setSubtaskType] = useState<IssueType>('task')
  const [subtaskTitle, setSubtaskTitle] = useState('')
  const [subtaskPriority, setSubtaskPriority] = useState<IssuePriority>('none')
  const [assigneeSearch, setAssigneeSearch] = useState('')
  const [subtaskAssigneeId, setSubtaskAssigneeId] = useState<string | null>(null)
  const [createError, setCreateError] = useState<string | null>(null)
  const [storyPointsDraft, setStoryPointsDraft] = useState<{ issueId: string; value: string } | null>(null)
  const [storyPointsError, setStoryPointsError] = useState<string | null>(null)
  const [dateDraft, setDateDraft] = useState<{ issueId: string; startDate: string; dueDate: string } | null>(null)
  const [dateError, setDateError] = useState<string | null>(null)
  const assigneeResults = useUsers(assigneeSearch)
  const issueQuery = useQuery({
    queryKey: ['issue', issueId],
    queryFn: () => getIssueDetails(issueId!),
    enabled: Boolean(issueId),
  })
  const issue = issueQuery.data
  const storyPointsInput = issue && storyPointsDraft?.issueId === issue.id
    ? storyPointsDraft.value
    : issue?.story_points == null ? '' : String(issue.story_points)
  const startDateInput = issue && dateDraft?.issueId === issue.id
    ? dateDraft.startDate
    : issue?.start_date ?? ''
  const dueDateInput = issue && dateDraft?.issueId === issue.id
    ? dateDraft.dueDate
    : issue?.due_date ?? ''
  const assignees = useAssigneeNames([
    ...(issue?.assignee_id ? [issue.assignee_id] : []),
    ...(issue?.subtasks.flatMap((subtask) => subtask.assignee_id ? [subtask.assignee_id] : []) ?? []),
  ])
  const createSubtaskMutation = useMutation({
    mutationFn: () => createIssue({
      project_id: issue!.project_id,
      parent_id: issue!.id,
      type: subtaskType,
      title: subtaskTitle.trim(),
      priority: subtaskPriority,
      assignee_id: subtaskAssigneeId,
    }),
    onSuccess: async () => {
      setSubtaskTitle('')
      setSubtaskType('task')
      setSubtaskPriority('none')
      setSubtaskAssigneeId(null)
      setAssigneeSearch('')
      setCreateError(null)
      setIsCreateOpen(false)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['issue', issueId] }),
        queryClient.invalidateQueries({ queryKey: ['issues', { project: issue!.project_id }] }),
      ])
    },
    onError: () => setCreateError('The subtask could not be created. Please try again.'),
  })
  const updateStoryPointsMutation = useMutation({
    mutationFn: () => updateIssueStoryPoints(
      issue!.id,
      storyPointsInput.trim() === '' ? null : Number(storyPointsInput),
    ),
    onSuccess: async (updatedIssue) => {
      setStoryPointsDraft({
        issueId: updatedIssue.id,
        value: updatedIssue.story_points == null ? '' : String(updatedIssue.story_points),
      })
      setStoryPointsError(null)
      refreshIssueActivityAfterIssueUpdate(queryClient, issue!.id)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['issue', issueId] }),
        queryClient.invalidateQueries({ queryKey: ['issues', { project: issue!.project_id }] }),
      ])
    },
    onError: () => setStoryPointsError('Story points could not be saved. Please try again.'),
  })
  const updateIssueDatesMutation = useMutation({
    mutationFn: () => updateIssueDates(issue!.id, {
      start_date: startDateInput || null,
      due_date: dueDateInput || null,
    }),
    onSuccess: async (updatedIssue) => {
      setDateDraft({
        issueId: updatedIssue.id,
        startDate: updatedIssue.start_date ?? '',
        dueDate: updatedIssue.due_date ?? '',
      })
      setDateError(null)
      refreshIssueActivityAfterIssueUpdate(queryClient, issue!.id)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['issue', issueId] }),
        queryClient.invalidateQueries({ queryKey: ['issues', { project: issue!.project_id }] }),
      ])
    },
    onError: () => setDateError('Issue dates could not be saved. Please try again.'),
  })

  if (issueQuery.isPending) {
    return <main className="workspace-page"><p className="workspace-state" role="status">Loading issue…</p></main>
  }
  if (issueQuery.isError || !issue) {
    return <main className="workspace-page"><p className="workspace-state workspace-state-error" role="alert">This issue could not be loaded.</p></main>
  }

  function submitSubtask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!subtaskTitle.trim()) return
    createSubtaskMutation.mutate()
  }

  function submitStoryPoints(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!event.currentTarget.reportValidity()) return
    setStoryPointsError(null)
    updateStoryPointsMutation.mutate()
  }

  function submitIssueDates(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (startDateInput && dueDateInput && startDateInput > dueDateInput) {
      setDateError('Start date cannot be after the due date.')
      return
    }
    setDateError(null)
    updateIssueDatesMutation.mutate()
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
            <span>Assignee: {assignees.nameOf(issue.assignee_id) ?? 'Unassigned'}</span>
          </div>
          <form className="story-points-form" onSubmit={submitStoryPoints}>
            <label htmlFor="issue-story-points">Story points</label>
            <div className="story-points-controls">
              <input
                id="issue-story-points"
                type="number"
                min="0"
                max="9999.9"
                step="0.1"
                inputMode="decimal"
                value={storyPointsInput}
                onChange={(event) => setStoryPointsDraft({ issueId: issue.id, value: event.target.value })}
                aria-describedby="story-points-help"
              />
              <span id="story-points-help">Current: {issue.story_points == null ? 'No estimate' : issue.story_points}</span>
              <button
                className="timeline-submit-button"
                type="submit"
                disabled={updateStoryPointsMutation.isPending || storyPointsInput === (issue.story_points == null ? '' : String(issue.story_points))}
              >
                {updateStoryPointsMutation.isPending ? 'Saving…' : 'Save estimate'}
              </button>
            </div>
            {storyPointsError && <p className="workspace-inline-error" role="alert">{storyPointsError}</p>}
          </form>
          <form className="story-points-form issue-date-form" onSubmit={submitIssueDates}>
            <fieldset>
              <legend>Issue dates</legend>
              <div className="story-points-controls issue-date-controls">
                <label htmlFor="issue-start-date">Start date</label>
                <input
                  id="issue-start-date"
                  type="date"
                  value={startDateInput}
                  onChange={(event) => setDateDraft({
                    issueId: issue.id,
                    startDate: event.target.value,
                    dueDate: dueDateInput,
                  })}
                />
                <label htmlFor="issue-due-date">Due date</label>
                <input
                  id="issue-due-date"
                  type="date"
                  value={dueDateInput}
                  onChange={(event) => setDateDraft({
                    issueId: issue.id,
                    startDate: startDateInput,
                    dueDate: event.target.value,
                  })}
                />
              </div>
            </fieldset>
            <span className="issue-date-help">Leave a date blank to clear it.</span>
            {dateError && <p className="workspace-inline-error" role="alert">{dateError}</p>}
            <button
              className="timeline-submit-button"
              type="submit"
              disabled={updateIssueDatesMutation.isPending || (
                startDateInput === (issue.start_date ?? '')
                && dueDateInput === (issue.due_date ?? '')
              )}
            >
              {updateIssueDatesMutation.isPending ? 'Saving…' : 'Save dates'}
            </button>
          </form>
          <div className="issue-detail-description">
            <h2>Description</h2>
            {issue.description ? <p>{issue.description}</p> : <p className="workspace-muted">No description provided.</p>}
          </div>
        </section>
        {issue.parent_id && issue.parent_key && (
          <p className="issue-parent-link">Subtask of <Link to={`/issues/${issue.parent_id}`}>{issue.parent_key}</Link></p>
        )}
        <section className="issue-subtasks" aria-labelledby="issue-subtasks-title">
          <div className="issue-subtasks-heading">
            <div>
              <p className="workspace-eyebrow">BREAK DOWN THE WORK</p>
              <h2 id="issue-subtasks-title">Subtasks <span>{issue.subtasks.length}</span></h2>
            </div>
            {!issue.parent_id && (
              <button className="timeline-submit-button" type="button" onClick={() => setIsCreateOpen((open) => !open)}>
                {isCreateOpen ? 'Cancel' : 'Add subtask'}
              </button>
            )}
          </div>
          {isCreateOpen && !issue.parent_id && (
            <form className="subtask-create-form" onSubmit={submitSubtask}>
              <label>Summary<input required maxLength={200} value={subtaskTitle} onChange={(event) => setSubtaskTitle(event.target.value)} /></label>
              <div className="subtask-form-row">
                <label>Type<select value={subtaskType} onChange={(event) => setSubtaskType(event.target.value as IssueType)}>
                  <option value="task">Task</option>
                  <option value="story">Story</option>
                  <option value="bug">Bug</option>
                </select></label>
                <label>Priority<select value={subtaskPriority} onChange={(event) => setSubtaskPriority(event.target.value as IssuePriority)}>
                  <option value="none">None</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select></label>
              </div>
              <label>Assignee
                <input
                  value={assigneeSearch}
                  onChange={(event) => {
                    setAssigneeSearch(event.target.value)
                    setSubtaskAssigneeId(null)
                  }}
                  placeholder="Search active users"
                  autoComplete="off"
                />
              </label>
              {assigneeSearch.trim().length >= 2 && assigneeResults.data && (
                <div className="mention-suggestions" role="listbox" aria-label="Assignee users">
                  {assigneeResults.data.map((candidate) => (
                    <button
                      type="button"
                      role="option"
                      aria-selected={subtaskAssigneeId === candidate.id}
                      key={candidate.id}
                      onClick={() => {
                        setSubtaskAssigneeId(candidate.id)
                        setAssigneeSearch(candidate.display_name || candidate.username)
                      }}
                    >
                      <strong>{candidate.display_name || candidate.username}</strong>
                      <span>@{candidate.username}</span>
                    </button>
                  ))}
                </div>
              )}
              {createError && <p className="workspace-inline-error" role="alert">{createError}</p>}
              <div className="subtask-create-footer">
                <span>Status starts at To Do. The parent sprint is inherited automatically.</span>
                <button className="timeline-submit-button" type="submit" disabled={!subtaskTitle.trim() || createSubtaskMutation.isPending}>
                  {createSubtaskMutation.isPending ? 'Creating…' : 'Create subtask'}
                </button>
              </div>
            </form>
          )}
          {issue.subtasks.length === 0 ? (
            <p className="timeline-empty">No subtasks yet.</p>
          ) : (
            <div className="subtask-list">
              {issue.subtasks.map((subtask) => (
                <article className="subtask-row" key={subtask.id}>
                  <div className="subtask-title">
                    <span className={`issue-type issue-type-${subtask.type}`}>{issueTypeNames[subtask.type]}</span>
                    <Link to={`/issues/${subtask.id}`}><strong>{subtask.key}</strong> {subtask.title}</Link>
                  </div>
                  <span className={`issue-status-tag issue-status-${subtask.status}`}>{statusNames[subtask.status]}</span>
                  <span className={`issue-priority issue-priority-${subtask.priority}`}>{priorityNames[subtask.priority]}</span>
                  <span className="subtask-assignee">{assignees.nameOf(subtask.assignee_id) ?? 'Unassigned'}</span>
                </article>
              ))}
            </div>
          )}
        </section>
        <ActivityTimeline issueId={issue.id} />
      </div>
    </main>
  )
}

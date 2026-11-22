import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import {
  createIssue,
  createIssueLink,
  deleteIssueLink,
  getIssue,
  getProjectIssues,
  updateIssue,
  type IssuePriority,
  type IssueType,
} from '../../api/issues'
import { useUsers } from '../../hooks/useUsers'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { ProjectWorkspace } from '../projects/ProjectWorkspace'
import { ActivityTimeline } from './ActivityTimeline'
import { useProject } from '../projects/useProject'
import { refreshIssueActivityAfterIssueUpdate } from './activityRefresh'

export function IssueDetailPage() {
  const { projectId, issueId } = useParams()
  const queryClient = useQueryClient()
  const issueQuery = useQuery({
    queryKey: ['issue', issueId],
    queryFn: () => getIssue(issueId!),
    enabled: Boolean(issueId),
  })

  const issue = issueQuery.data
  const effectiveProjectId = projectId ?? issue?.project_id
  const projectQuery = useProject(effectiveProjectId)
  const project = projectQuery.project

  const issuesQuery = useQuery({
    queryKey: ['issues', { project: projectId }],
    queryFn: () => getProjectIssues({ projectId: effectiveProjectId! }),
    enabled: Boolean(effectiveProjectId),
  })

  const [storyPoints, setStoryPoints] = useState('')
  const [startDate, setStartDate] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [selectedLabels, setSelectedLabels] = useState<string[]>([])
  const [labelInput, setLabelInput] = useState('')
  const [subtaskTitle, setSubtaskTitle] = useState('')
  const [subtaskType, setSubtaskType] = useState<IssueType>('task')
  const [subtaskPriority, setSubtaskPriority] = useState<IssuePriority>('none')
  const [assigneeSearch, setAssigneeSearch] = useState('')
  const [subtaskAssigneeId, setSubtaskAssigneeId] = useState<string | null>(null)
  const [createSubtaskOpen, setCreateSubtaskOpen] = useState(false)
  const assigneeResults = useUsers(assigneeSearch)
  const assignees = useAssigneeNames([
    ...(issue?.assignee_id ? [issue.assignee_id] : []),
    ...(issue?.subtasks.map((item) => item.assignee_id).filter((id): id is string => Boolean(id)) ?? []),
  ])
  const [linkedIssueId, setLinkedIssueId] = useState('')
  const [linkType, setLinkType] = useState<'blocks' | 'relates_to' | 'duplicates'>('relates_to')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!issue) return
    setStoryPoints(issue.story_points?.toString() ?? '')
    setStartDate(issue.start_date ?? '')
    setDueDate(issue.due_date ?? '')
    setSelectedLabels(issue.labels)
    setLabelInput('')
  }, [issue])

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
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['issue', issueId] }),
      queryClient.invalidateQueries({ queryKey: ['issues'] }),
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

      return updateIssue(issueId!, {
        story_points: points,
        start_date: startDate || null,
        due_date: dueDate || null,
        labels: normalizedLabels,
      })
    },
    onSuccess: async () => {
      if (issueId) refreshIssueActivityAfterIssueUpdate(queryClient, issueId)
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  const linkMutation = useMutation({
    mutationFn: () => {
      if (!linkedIssueId) throw new Error('Select an issue to link.')
      if (linkedIssueId === issueId) throw new Error('An issue cannot link to itself.')
      return createIssueLink(issueId!, linkedIssueId, linkType)
    },
    onSuccess: async () => {
      setLinkedIssueId('')
      setError('')
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  const unlinkMutation = useMutation({
    mutationFn: (linkedId: string) => deleteIssueLink(issueId!, linkedId),
    onSuccess: refreshIssue,
    onError: (err: Error) => setError(err.message),
  })

  const subtaskMutation = useMutation({
    mutationFn: () => {
      if (!subtaskTitle.trim()) {
        throw new Error('Subtask title is required.')
      }

      if (!issue) throw new Error('Issue is not loaded.')
      return createIssue({
        project_id: issue.project_id,
        parent_id: issue.id,
        type: subtaskType,
        title: subtaskTitle.trim(),
        priority: subtaskPriority,
        assignee_id: subtaskAssigneeId,
      })
    },
    onSuccess: async () => {
      setSubtaskTitle('')
      setSubtaskType('task')
      setSubtaskPriority('none')
      setAssigneeSearch('')
      setSubtaskAssigneeId(null)
      setCreateSubtaskOpen(false)
      setError('')
      await refreshIssue()
    },
    onError: (err: Error) => setError(err.message),
  })

  if (projectQuery.isPending || issueQuery.isPending) {
    return <main className="workspace-page"><p>Loading issue...</p></main>
  }

  if (projectQuery.isError || issueQuery.isError || !project || !issue) {
    return <main className="workspace-page"><p role="alert">Unable to load issue.</p></main>
  }

  const availableLabels = [...new Set(
    (issuesQuery.data ?? []).flatMap((item) => item.labels),
  )]

  return (
    <ProjectWorkspace project={project} view="backlog">
      <section className="backlog-section">
        <p>
          <Link to={`/projects/${effectiveProjectId}/backlog`}>Backlog</Link>
          {' / '}
          {issue.key}
        </p>

        <h2>{issue.key}: {issue.title}</h2>
        <p>{issue.description || 'No description provided.'}</p>

        <h3>Advanced fields</h3>

        <form onSubmit={(event) => {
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

          <button type="submit" disabled={updateMutation.isPending}>
            {updateMutation.isPending ? 'Saving...' : 'Save changes'}
          </button>
        </form>

        <h3>Related issues ({issue.issue_links.length})</h3>
        {issue.issue_links.length > 0 ? (
          <ul>
            {issue.issue_links.map((linkedIssue) => (
              <li key={linkedIssue.linked_issue_id}>
                <strong>{linkedIssue.linked_issue_key}</strong>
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

        <form onSubmit={(event) => {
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
              .filter((item) => !issue.issue_links.some((link) => link.linked_issue_id === item.id))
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

        <h3>Subtasks ({issue.subtasks.length})</h3>
        {issue.subtasks.length ? (
          <ul>
            {issue.subtasks.map((subtask) => (
              <li key={subtask.id}>
                <strong>{subtask.key}</strong> — {subtask.title}
                {' · '}{subtask.type} · {subtask.status} · {subtask.priority}
                {' · '}{assignees.nameOf(subtask.assignee_id) ?? 'Unassigned'}
              </li>
            ))}
          </ul>
        ) : <p>No subtasks yet.</p>}

        <button type="button" onClick={() => setCreateSubtaskOpen((open) => !open)}>
          {createSubtaskOpen ? 'Cancel' : 'Add subtask'}
        </button>
        {createSubtaskOpen && (
          <form onSubmit={(event) => {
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
            <label htmlFor="subtask-type">Type</label>
            <select id="subtask-type" value={subtaskType}
              onChange={(event) => setSubtaskType(event.target.value as IssueType)}>
              <option value="task">Task</option>
              <option value="story">Story</option>
              <option value="bug">Bug</option>
            </select>
            <label htmlFor="subtask-priority">Priority</label>
            <select id="subtask-priority" value={subtaskPriority}
              onChange={(event) => setSubtaskPriority(event.target.value as IssuePriority)}>
              <option value="none">None</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
            <label htmlFor="subtask-assignee">Assignee</label>
            <input id="subtask-assignee" value={assigneeSearch}
              onChange={(event) => {
                setAssigneeSearch(event.target.value)
                setSubtaskAssigneeId(null)
              }} placeholder="Search active users" autoComplete="off" />
            {assigneeSearch.trim().length >= 2 && assigneeResults.data && (
              <ul role="listbox" aria-label="Assignee users">
                {assigneeResults.data.map((candidate) => (
                  <li key={candidate.id}>
                    <button type="button" role="option"
                      aria-selected={subtaskAssigneeId === candidate.id}
                      onClick={() => {
                        setSubtaskAssigneeId(candidate.id)
                        setAssigneeSearch(candidate.display_name || candidate.username)
                      }}>
                      {candidate.display_name || candidate.username} (@{candidate.username})
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <button type="submit" disabled={!subtaskTitle.trim() || subtaskMutation.isPending}>
              {subtaskMutation.isPending ? 'Creating...' : 'Create subtask'}
            </button>
          </form>
        )}

        {error && <p role="alert">{error}</p>}
        {updateMutation.isSuccess && <p role="status">Issue updated successfully.</p>}
        {subtaskMutation.isSuccess && <p role="status">Subtask created successfully.</p>}
      </section>
      <ActivityTimeline issueId={issue.id} />
    </ProjectWorkspace>
  )
}

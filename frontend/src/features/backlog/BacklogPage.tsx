import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, pointerWithin, rectIntersection,
  useDraggable, useDroppable, useSensor, useSensors, type DragEndEvent,
} from '@dnd-kit/core'
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode, type SubmitEvent } from 'react'
import { useParams } from 'react-router-dom'

import { getProjectIssues, updateIssue } from '../../api/issues'
import { createSprint, getProjectSprints, type Sprint } from '../../api/sprints'
import { IssueCard } from '../board/IssueCard'
import { ProjectWorkspace } from '../projects/ProjectWorkspace'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { useProject } from '../projects/useProject'
import { getRankNeighbors } from '../board/rankNeighbors'
import { useRankIssue } from '../board/useRankIssue'

function DraggableIssueCard(props: {
  issue: Parameters<typeof IssueCard>[0]['issue']
  projectId: string
  assigneeName?: string
  sprints: Sprint[]
  disabled: boolean
  onAssign: (sprintId: string | null) => void
  onMoveUp?: () => void
  onMoveDown?: () => void
  moveUpDisabled?: boolean
  moveDownDisabled?: boolean
  isMoving?: boolean
}) {
  const { issue, projectId, assigneeName, sprints, disabled, onAssign } = props
  const { listeners, setNodeRef, isDragging } =
    useDraggable({ id: issue.id, disabled, data: { issueId: issue.id } })
  return (
      <IssueCard issue={issue} projectId={projectId} assigneeName={assigneeName} compact
        onMoveUp={props.onMoveUp} onMoveDown={props.onMoveDown}
        moveUpDisabled={props.moveUpDisabled} moveDownDisabled={props.moveDownDisabled}
        isMoving={props.isMoving} dragRef={setNodeRef} dragListeners={listeners}
        isDragging={isDragging}
        dragHandle={<IssueCardActions issue={issue} sprints={sprints} disabled={disabled} onAssign={onAssign} />} />
  )
}

function IssueCardActions({ issue, sprints, disabled, onAssign }: {
  issue: Parameters<typeof IssueCard>[0]['issue']
  sprints: Sprint[]
  disabled: boolean
  onAssign: (sprintId: string | null) => void
}) {
  const destinationSprints = sprints.filter((sprint) =>
    sprint.state !== 'completed' && sprint.id !== issue.sprint_id,
  )
  return (
          <div className="backlog-issue-actions">
            <label className="backlog-sprint-select">
              <span className="sr-only">Move {issue.key} to</span>
              <select aria-label={`Move ${issue.key} to sprint`} value="" disabled={disabled}
                onChange={(event) => {
                  if (event.target.value === 'backlog') onAssign(null)
                  else if (event.target.value) onAssign(event.target.value)
                }}>
                <option value="">Move to…</option>
                {issue.sprint_id != null && <option value="backlog">Backlog</option>}
                {destinationSprints.map((sprint) => (
                  <option key={sprint.id} value={sprint.id}>{sprint.name}</option>
                ))}
              </select>
            </label>
          </div>
  )
}

function SprintDropTarget({ sprintId, sprintName, disabled, children }: {
  sprintId: string
  sprintName: string
  disabled: boolean
  children: ReactNode
}) {
  const { setNodeRef, isOver } = useDroppable({
    id: `sprint:${sprintId}`,
    data: { destination: 'sprint', sprintId },
    disabled,
  })
  return (
    <div ref={setNodeRef} className={isOver ? 'sprint-drop-target sprint-drop-target-over' : 'sprint-drop-target'}
      role="region" aria-label={`Sprint drop target: ${sprintName}`}>
      {children}
    </div>
  )
}

function BacklogDropTarget({ disabled, children }: { disabled: boolean; children: ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({
    id: 'backlog',
    data: { destination: 'backlog' },
    disabled,
  })
  return (
    <div ref={setNodeRef}
      className={`backlog-drop-target${isOver ? ' backlog-drop-target-over' : ''}`}
      role="region" aria-label="Backlog drop target">
      {children}
    </div>
  )
}

function formatSprintDates(start: string | null, end: string | null) {
  if (!start && !end) return 'Dates not set'
  const format = (value: string) =>
    new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(
      new Date(`${value}T00:00:00`),
    )
  if (start && end) return `${format(start)} – ${format(end)}`
  return start ? `Starts ${format(start)}` : `Ends ${format(end!)}`
}

function ProjectLoadingState({ message, isError = false }: { message: string; isError?: boolean }) {
  return (
    <main className="workspace-page">
      <div className={isError ? 'workspace-state workspace-state-error' : 'workspace-state'} role={isError ? 'alert' : 'status'}>
        {message}
      </div>
    </main>
  )
}

export function BacklogPage() {
  const queryClient = useQueryClient()
  const { projectId } = useParams()
  const [showSprintForm, setShowSprintForm] = useState(false)
  const [sprintError, setSprintError] = useState('')
  const [assignmentError, setAssignmentError] = useState('')
  const [assignmentMessage, setAssignmentMessage] = useState('')
  const [activeIssueId, setActiveIssueId] = useState<string | null>(null)
  const projectQuery = useProject(projectId)
  const project = projectQuery.project
  const sprintsQuery = useQuery({
    queryKey: ['sprints', projectId],
    queryFn: () => getProjectSprints(projectId!),
    enabled: Boolean(project),
  })
  const backlogQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: 'none' }],
    queryFn: () => getProjectIssues({ projectId: projectId!, sprint: 'none' }),
    enabled: Boolean(project),
  })
  const sprints = sprintsQuery.data?.items ?? []
  const sprintMutation = useMutation({
    mutationFn: createSprint,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['sprints', projectId] })
      setShowSprintForm(false)
      setSprintError('')
    },
    onError: () => setSprintError('Could not create the sprint. Check the details and try again.'),
  })
  const assignmentMutation = useMutation({
    mutationFn: ({ issueId, sprintId }: { issueId: string; sprintId: string | null }) =>
      updateIssue(issueId, { sprint_id: sprintId }),
    onMutate: () => {
      setAssignmentError('')
      setAssignmentMessage('')
    },
    onSuccess: async () => {
      setAssignmentMessage('Issue location updated.')
      await queryClient.invalidateQueries({ queryKey: ['issues', { project: projectId }] })
    },
    onError: () => {
      setAssignmentMessage('')
      setAssignmentError('Could not move the issue. It remains in its previous location.')
    },
  })
  const sprintIssueQueries = useQueries({
    queries: sprints.map((sprint) => ({
      queryKey: ['issues', { project: projectId, sprint: sprint.id }],
      queryFn: () => getProjectIssues({ projectId: projectId!, sprint: sprint.id }),
      enabled: Boolean(project),
    })),
  })
  const allIssues = [
    ...(backlogQuery.data ?? []),
    ...sprintIssueQueries.flatMap((query) => query.data ?? []),
  ]
  const assignees = useAssigneeNames(
    allIssues.flatMap((issue) => (issue.assignee_id ? [issue.assignee_id] : [])),
  )
  const rankMutation = useRankIssue(projectId)
  const rankIndexReady =
    backlogQuery.isSuccess &&
    sprintsQuery.isSuccess &&
    sprintIssueQueries.every((query) => query.isSuccess)
  const assignableSprints = sprints.filter((sprint) => sprint.state !== 'completed')
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor),
  )
  const activeIssue = allIssues.find((issue) => issue.id === activeIssueId)

  function assignIssue(issueId: string, sprintId: string | null) {
    const issue = allIssues.find((item) => item.id === issueId)
    if (issue && issue.sprint_id !== sprintId) {
      assignmentMutation.mutate({ issueId, sprintId })
    }
  }

  function moveIssue(
    issueId: string,
    targetId: string,
    placement: 'before' | 'after',
  ) {
    const neighbors = getRankNeighbors(allIssues, issueId, targetId, placement)
    if (neighbors) rankMutation.mutate({ issueId, ...neighbors })
  }

  function submitSprint(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sprintMutation.isPending) return
    const form = new FormData(event.currentTarget)
    const name = String(form.get('name') ?? '').trim()
    const goal = String(form.get('goal') ?? '').trim()
    const startDate = String(form.get('start_date') ?? '')
    const endDate = String(form.get('end_date') ?? '')
    if (!name) {
      setSprintError('Enter a sprint name.')
      event.currentTarget.querySelector<HTMLInputElement>('[name="name"]')?.focus()
      return
    }
    if (startDate && endDate && startDate > endDate) {
      setSprintError('Start date cannot be after end date.')
      return
    }
    sprintMutation.mutate({
      project_id: projectId!, name, goal: goal || null,
      start_date: startDate || null, end_date: endDate || null,
    })
  }

  function finishIssueDrag({ active, over }: DragEndEvent) {
    setActiveIssueId(null)
    const destination = over?.data.current?.destination
    const sprintId = destination === 'backlog' ? null : over?.data.current?.sprintId
    const issueId = String(active.id)
    if (
      (destination === 'backlog' || (destination === 'sprint' && typeof sprintId === 'string')) &&
      allIssues.some((issue) => issue.id === issueId) &&
      (sprintId === null || assignableSprints.some((sprint) => sprint.id === sprintId))
    ) {
      assignIssue(issueId, sprintId)
    }
  }

  if (projectQuery.isPending) return <ProjectLoadingState message="Loading project…" />
  if (projectQuery.isError) return <ProjectLoadingState message="We couldn’t load this project." isError />
  if (!project) return <ProjectLoadingState message="This project could not be found." isError />

  return (
    <ProjectWorkspace project={project} view="backlog">
      <section className="backlog-intro">
        <div>
          <p className="workspace-eyebrow">PLAN THE WORK</p>
          <h2>Backlog</h2>
          <p className="workspace-muted">Unscheduled issues and work organized into sprints.</p>
        </div>
        <div className="backlog-summary">
          <span><strong>{backlogQuery.data?.length ?? '—'}</strong> in backlog</span>
          <span><strong>{sprints.length}</strong> sprints</span>
        </div>
      </section>

      {(backlogQuery.isError || sprintsQuery.isError) && (
        <div className="workspace-inline-error" role="alert">
          Some project work could not be loaded. Refresh to try again.
        </div>
      )}
      {rankMutation.isError && (
        <div className="workspace-inline-error" role="alert">The issue order couldn’t be updated. It has been refreshed to the saved order.</div>
      )}

      {assignmentError && <div className="workspace-inline-error" role="alert">{assignmentError}</div>}
      {assignmentMutation.isPending && <p role="status">Moving issue…</p>}
      {assignmentMessage && <p role="status">{assignmentMessage}</p>}

      <DndContext sensors={sensors} collisionDetection={(args) => {
        const pointerHits = pointerWithin(args)
        return pointerHits.length ? pointerHits : rectIntersection(args)
      }} onDragStart={({ active }) => setActiveIssueId(String(active.id))}
        onDragCancel={() => setActiveIssueId(null)} onDragEnd={finishIssueDrag}>
      <section className="backlog-section" aria-labelledby="backlog-issues-title">
        <div className="section-heading-row">
          <div className="section-heading-icon backlog-icon" aria-hidden="true">↓</div>
          <div>
            <h2 id="backlog-issues-title">Backlog</h2>
            <p>Issues waiting to be planned</p>
          </div>
          <span className="section-count">{backlogQuery.data?.length ?? 0}</span>
        </div>
        <BacklogDropTarget disabled={assignmentMutation.isPending}>
        {backlogQuery.isPending ? (
          <div className="workspace-subtle-state" role="status">Loading backlog…</div>
        ) : backlogQuery.isError ? null : backlogQuery.data?.length ? (
          <div className="backlog-issue-list">
            {backlogQuery.data.map((issue, index) => (
              <DraggableIssueCard
                key={issue.id}
                issue={issue}
                projectId={projectId!}
                assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                sprints={assignableSprints}
                disabled={assignmentMutation.isPending}
                onAssign={(sprintId) => assignIssue(issue.id, sprintId)}
                onMoveUp={index > 0 ? () => moveIssue(issue.id, backlogQuery.data[index - 1].id, 'before') : undefined}
                onMoveDown={index < backlogQuery.data.length - 1 ? () => moveIssue(issue.id, backlogQuery.data[index + 1].id, 'after') : undefined}
                moveUpDisabled={!rankIndexReady}
                moveDownDisabled={!rankIndexReady}
                isMoving={rankMutation.isPending}
              />
            ))}
          </div>
        ) : (
          <div className="workspace-subtle-state">Your backlog is clear. New unscheduled issues will show up here.</div>
        )}
        </BacklogDropTarget>
      </section>

      <section className="sprint-section" aria-labelledby="sprints-title">
        <div className="section-heading-row sprint-list-heading">
          <div className="section-heading-icon sprint-icon" aria-hidden="true">◷</div>
          <div>
            <h2 id="sprints-title">Sprints</h2>
            <p>Planned, active, and completed iterations</p>
          </div>
          <span className="section-count">{sprints.length}</span>
          <button type="button" className="work-primary" onClick={() => {
            setSprintError('')
            setShowSprintForm((visible) => !visible)
          }} aria-expanded={showSprintForm}>
            {showSprintForm ? 'Cancel' : 'Create sprint'}
          </button>
        </div>
        {showSprintForm && (
          <form className="sprint-create-form" onSubmit={submitSprint} aria-label="Create sprint">
            <label>Sprint name<input name="name" required maxLength={100} autoFocus /></label>
            <label>Goal (optional)<textarea name="goal" rows={2} /></label>
            <label>Start date (optional)<input name="start_date" type="date" /></label>
            <label>End date (optional)<input name="end_date" type="date" /></label>
            {sprintError && <p className="workspace-inline-error" role="alert">{sprintError}</p>}
            {sprintMutation.isPending && <p role="status">Creating sprint…</p>}
            <div className="sprint-create-actions">
              <button type="submit" className="work-primary" disabled={sprintMutation.isPending}>Save sprint</button>
              <button type="button" className="work-secondary" disabled={sprintMutation.isPending} onClick={() => setShowSprintForm(false)}>Cancel</button>
            </div>
          </form>
        )}
        {sprintsQuery.isPending ? (
          <div className="workspace-subtle-state" role="status">Loading sprints…</div>
        ) : sprintsQuery.isError ? null : sprints.length === 0 ? (
          <div className="workspace-subtle-state">No sprints for this project yet.</div>
        ) : (
          <div className="sprint-list">
            {sprints.map((sprint, index) => {
              const issues = sprintIssueQueries[index]?.data ?? []
              const query = sprintIssueQueries[index]
              return (
                <SprintDropTarget key={sprint.id} sprintId={sprint.id} sprintName={sprint.name}
                  disabled={assignmentMutation.isPending || sprint.state === 'completed'}>
                <details className="sprint-panel" open={sprint.state === 'active'}>
                  <summary>
                    <span className="sprint-chevron" aria-hidden="true">⌄</span>
                    <span className={`sprint-state-dot sprint-state-${sprint.state}`} aria-hidden="true" />
                    <span className="sprint-summary-main">
                      <strong>{sprint.name}</strong>
                      <span>{formatSprintDates(sprint.start_date, sprint.end_date)}</span>
                    </span>
                    <span className={`sprint-state-label sprint-state-label-${sprint.state}`}>{sprint.state}</span>
                    <span className="section-count">{query?.isPending ? '…' : issues.length}</span>
                  </summary>
                  <div className="sprint-panel-content">
                    {query?.isError ? (
                      <div className="workspace-inline-error" role="alert">Couldn’t load issues for this sprint.</div>
                    ) : query?.isPending ? (
                      <div className="workspace-subtle-state" role="status">Loading sprint issues…</div>
                    ) : issues.length ? (
                      <div className="backlog-issue-list">
                        {issues.map((issue, issueIndex) => (
                          <DraggableIssueCard
                            key={issue.id}
                            issue={issue}
                            projectId={projectId!}
                            assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                            sprints={assignableSprints}
                            disabled={assignmentMutation.isPending}
                            onAssign={(sprintId) => assignIssue(issue.id, sprintId)}
                            onMoveUp={issueIndex > 0 ? () => moveIssue(issue.id, issues[issueIndex - 1].id, 'before') : undefined}
                            onMoveDown={issueIndex < issues.length - 1 ? () => moveIssue(issue.id, issues[issueIndex + 1].id, 'after') : undefined}
                            moveUpDisabled={!rankIndexReady}
                            moveDownDisabled={!rankIndexReady}
                            isMoving={rankMutation.isPending}
                          />
                        ))}
                      </div>
                    ) : (
                      <div className="workspace-subtle-state">No issues are assigned to this sprint.</div>
                    )}
                  </div>
                </details>
                </SprintDropTarget>
              )
            })}
          </div>
        )}
      </section>
      <DragOverlay dropAnimation={null}>
        {activeIssue && <div className="issue-card issue-card-dragging">{activeIssue.key} {activeIssue.title}</div>}
      </DragOverlay>
      </DndContext>
    </ProjectWorkspace>
  )
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState, type DragEvent } from 'react'
import { useParams } from 'react-router-dom'

import { getProjectIssues, type IssueListItem, type IssueStatus } from '../../api/issues'
import { completeSprint, getProjectSprints, startSprint, type Sprint } from '../../api/sprints'
import { ProjectWorkspace } from '../projects/ProjectWorkspace'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { useProject } from '../projects/useProject'
import { IssueCard } from './IssueCard'
import { getRankNeighbors, getRankNeighborsAtEnd } from './rankNeighbors'
import { useBoardMove } from './useBoardMove'
import { useRankIssue } from './useRankIssue'

const columns: { status: IssueStatus; title: string; color: string }[] = [
  { status: 'todo', title: 'To Do', color: 'todo' },
  { status: 'in_progress', title: 'In Progress', color: 'progress' },
  { status: 'in_review', title: 'In Review', color: 'review' },
  { status: 'done', title: 'Done', color: 'done' },
]
const EMPTY_ISSUES: IssueListItem[] = []

function IssuePageState({ message, isError = false }: { message: string; isError?: boolean }) {
  return (
    <main className="workspace-page">
      <div className={isError ? 'workspace-state workspace-state-error' : 'workspace-state'} role={isError ? 'alert' : 'status'}>
        {message}
      </div>
    </main>
  )
}

function byRank(issues: IssueListItem[]) {
  return [...issues].sort((left, right) =>
    left.rank < right.rank ? -1 : left.rank > right.rank ? 1 : 0,
  )
}

export function BoardPage() {
  const { projectId } = useParams()
  const projectQuery = useProject(projectId)
  const project = projectQuery.project
  const queryClient = useQueryClient()
  const sprintKey = ['sprints', projectId]
  const sprintsQuery = useQuery({
    queryKey: sprintKey,
    queryFn: () => getProjectSprints(projectId!),
    enabled: Boolean(project),
  })
  const sprints = sprintsQuery.data?.items ?? []
  const activeSprint = sprints.find((sprint) => sprint.state === 'active')
  const [scope, setScope] = useState('active')
  const effectiveScope = scope === 'active' && !activeSprint ? 'all' : scope
  const sprintFilter = effectiveScope === 'all' ? undefined : effectiveScope
  const selectedSprint = effectiveScope === 'active'
    ? activeSprint
    : sprints.find((sprint) => sprint.id === effectiveScope)
  const lifecycle = useMutation({
    mutationFn: async (sprint: Sprint) => sprint.state === 'planned'
      ? startSprint(sprint.id)
      : (await completeSprint(sprint.id)).sprint,
    onSuccess: async (sprint) => {
      await queryClient.cancelQueries({ queryKey: sprintKey })
      queryClient.setQueryData<Awaited<ReturnType<typeof getProjectSprints>>>(sprintKey, (data) =>
        data && { items: data.items.map((item) => item.id === sprint.id ? sprint : item) },
      )
      setScope(sprint.state === 'active' ? 'active' : sprint.id)
    },
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: sprintKey }),
        queryClient.invalidateQueries({ queryKey: ['issues', { project: projectId }] }),
      ])
    },
  })
  const allIssuesQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: 'all' }],
    queryFn: () => getProjectIssues({ projectId: projectId! }),
    enabled: Boolean(project),
  })
  const issuesQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: sprintFilter ?? 'all' }],
    queryFn: () => getProjectIssues({ projectId: projectId!, sprint: sprintFilter }),
    enabled: Boolean(project) && !sprintsQuery.isPending,
  })
  const issues = issuesQuery.data ?? EMPTY_ISSUES
  const rankMutation = useRankIssue(projectId)
  const boardMove = useBoardMove(projectId)
  const draggedIssueId = useRef<string | null>(null)
  const [draggingIssue, setDraggingIssue] = useState<string | null>(null)
  const [groupBy, setGroupBy] = useState<'none' | 'assignee'>('none')
  const assignees = useAssigneeNames(
    issues.flatMap((issue) => (issue.assignee_id ? [issue.assignee_id] : [])),
  )

  const lanes = useMemo(() => {
    if (groupBy === 'none') {
      return [{ id: 'all', label: '', issues }]
    }

    const groups = new Map<string, IssueListItem[]>()
    for (const issue of issues) {
      const id = issue.assignee_id ?? 'unassigned'
      groups.set(id, [...(groups.get(id) ?? []), issue])
    }

    const entries = groups.size > 0
      ? [...groups.entries()]
      : [['empty', [] as IssueListItem[]] as [string, IssueListItem[]]]

    return entries
      .map(([id, laneIssues]) => ({
        id,
        label: id === 'empty' ? 'No assignees' : id === 'unassigned' ? 'Unassigned' : assignees.nameOf(id) ?? 'Deleted user',
        issues: laneIssues,
      }))
      .sort((left, right) => {
        if (left.id === 'unassigned') return -1
        if (right.id === 'unassigned') return 1
        return left.label.localeCompare(right.label)
      })
  }, [assignees, groupBy, issues])

  function moveIssue(
    issueId: string,
    targetId: string,
    placement: 'before' | 'after',
  ) {
    const neighbors = getRankNeighbors(
      allIssuesQuery.data ?? EMPTY_ISSUES,
      issueId,
      targetId,
      placement,
    )
    if (neighbors) rankMutation.mutate({ issueId, ...neighbors })
  }

  function handleDrop(
    event: DragEvent<HTMLElement>,
    destinationStatus: IssueStatus,
    laneIssues: IssueListItem[],
  ) {
    event.preventDefault()
    const issueId = draggedIssueId.current
    draggedIssueId.current = null
    setDraggingIssue(null)
    if (!issueId || allIssuesQuery.isPending || allIssuesQuery.isError) return

    const movingIssue = allIssuesQuery.data?.find((issue) => issue.id === issueId)
    if (!movingIssue) return

    const destinationIssues = byRank(
      laneIssues.filter(
        (issue) => issue.id !== issueId && issue.status === destinationStatus,
      ),
    )
    const neighbors = destinationIssues.length
      ? getRankNeighbors(
          allIssuesQuery.data ?? EMPTY_ISSUES,
          issueId,
          destinationIssues[destinationIssues.length - 1].id,
          'after',
        )
      : getRankNeighborsAtEnd(allIssuesQuery.data ?? EMPTY_ISSUES, issueId)
    if (!neighbors) return

    boardMove.mutate({
      issue: movingIssue,
      status: destinationStatus,
      ...neighbors,
    })
  }

  function handleDragOver(event: DragEvent<HTMLElement>) {
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  }

  if (projectQuery.isPending) return <IssuePageState message="Loading project…" />
  if (projectQuery.isError) return <IssuePageState message="We couldn’t load this project." isError />
  if (!project) return <IssuePageState message="This project could not be found." isError />

  return (
    <ProjectWorkspace project={project} view="board">
      <section className="board-toolbar">
        <div>
          <p className="workspace-eyebrow">TRACK THE WORK</p>
          <h2>Board</h2>
          <p className="workspace-muted">Issues grouped by status across this project.</p>
        </div>
        <div className="board-controls">
          <label className="board-control">
            <span>Sprint</span>
            <select value={effectiveScope} disabled={lifecycle.isPending} onChange={(event) => setScope(event.target.value)}>
              <option value="all">All project issues</option>
              {activeSprint && <option value="active">Active sprint · {activeSprint.name}</option>}
              {sprints.filter((sprint) => sprint.id !== activeSprint?.id).map((sprint) => (
                <option key={sprint.id} value={sprint.id}>{sprint.name} · {sprint.state}</option>
              ))}
            </select>
          </label>
          {selectedSprint && !sprintsQuery.isError &&
            (selectedSprint.state === 'active' || (selectedSprint.state === 'planned' && !activeSprint)) && (
            <button className="work-secondary" type="button"
              disabled={lifecycle.isPending || boardMove.isPending || rankMutation.isPending}
              onClick={() => lifecycle.mutate(selectedSprint)}>
              {selectedSprint.state === 'planned' ? 'Start Sprint' : 'Complete Sprint'}
            </button>
          )}
          <label className="board-control">
            <span>Group by</span>
            <select value={groupBy} onChange={(event) => setGroupBy(event.target.value as 'none' | 'assignee')}>
              <option value="none">None</option>
              <option value="assignee">Assignee</option>
            </select>
          </label>
        </div>
      </section>
      {lifecycle.isPending && <p role="status">Updating sprint…</p>}
      {lifecycle.isError && (
        <div className="workspace-inline-error" role="alert">{lifecycle.error.message}</div>
      )}

      {sprintsQuery.isError && (
        <div className="workspace-inline-error" role="alert">Sprint data couldn’t be loaded. Showing all project issues.</div>
      )}
      {issuesQuery.isError && (
        <div className="workspace-inline-error" role="alert">We couldn’t load board issues. Refresh to try again.</div>
      )}
      {rankMutation.isError && (
        <div className="workspace-inline-error" role="alert">The issue order couldn’t be updated. It has been refreshed to the saved order.</div>
      )}
      {boardMove.isError && (
        <div className="workspace-inline-error" role="alert">
          {boardMove.error instanceof Error && boardMove.error.message.includes('rollback request')
            ? 'The move failed and the server could not restore the previous status. Refresh the board to check the saved state.'
            : 'The move failed. The board has been restored to the saved status and order.'}
        </div>
      )}
      {issuesQuery.isPending ? (
        <div className="workspace-state board-loading" role="status">Loading board issues…</div>
      ) : !issuesQuery.isError && (
        <section className="board-surface" aria-label="Issue board">
          {groupBy === 'assignee' ? lanes.map((lane) => (
            <div className="board-lane" key={lane.id}>
              <div className="board-lane-heading">
                <span className="board-lane-avatar" aria-hidden="true">
                  {lane.id === 'unassigned' ? '—' : lane.label.slice(0, 1).toUpperCase()}
                </span>
                <h3>{lane.label}</h3>
                <span>{lane.issues.length} {lane.issues.length === 1 ? 'issue' : 'issues'}</span>
              </div>
              <div className="board-columns">
                {columns.map((column) => {
                  const columnIssues = byRank(lane.issues.filter((issue) => issue.status === column.status))
                  return (
                    <section
                      className={`board-column${draggingIssue ? ' board-column-droppable' : ''}`}
                      key={column.status}
                      aria-label={`${lane.label ? `${lane.label}, ` : ''}${column.title}`}
                      onDragOver={handleDragOver}
                      onDrop={(event) => handleDrop(event, column.status, lane.issues)}
                    >
                      <div className="board-column-heading">
                        <span className={`board-status-dot board-status-${column.color}`} aria-hidden="true" />
                        <h4>{column.title}</h4>
                        <span className="board-column-count">{columnIssues.length}</span>
                      </div>
                      <div className="board-column-cards">
                        {columnIssues.map((issue, index) => (
                          <IssueCard
                            key={issue.id}
                            issue={issue}
                            projectId={projectId!}
                            assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                            onMoveUp={index > 0 ? () => moveIssue(issue.id, columnIssues[index - 1].id, 'before') : undefined}
                            onMoveDown={index < columnIssues.length - 1 ? () => moveIssue(issue.id, columnIssues[index + 1].id, 'after') : undefined}
                            moveUpDisabled={allIssuesQuery.isPending}
                            moveDownDisabled={allIssuesQuery.isPending}
                            isMoving={rankMutation.isPending || boardMove.isPending}
                            draggable={!rankMutation.isPending && !boardMove.isPending}
                            isDragging={draggingIssue === issue.id}
                            onDragStart={(event) => {
                              draggedIssueId.current = issue.id
                              setDraggingIssue(issue.id)
                              if (event.dataTransfer) {
                                event.dataTransfer.effectAllowed = 'move'
                                event.dataTransfer.setData('text/plain', issue.id)
                              }
                            }}
                            onDragEnd={() => {
                              draggedIssueId.current = null
                              setDraggingIssue(null)
                            }}
                          />
                        ))}
                        {columnIssues.length === 0 && <p className="board-column-empty">No issues</p>}
                      </div>
                    </section>
                  )
                })}
              </div>
            </div>
          )) : (
            <div className="board-columns board-columns-single">
              {columns.map((column) => {
                const columnIssues = byRank(issues.filter((issue) => issue.status === column.status))
                return (
                  <section
                    className={`board-column${draggingIssue ? ' board-column-droppable' : ''}`}
                    key={column.status}
                    aria-label={column.title}
                    onDragOver={handleDragOver}
                    onDrop={(event) => handleDrop(event, column.status, issues)}
                  >
                    <div className="board-column-heading">
                      <span className={`board-status-dot board-status-${column.color}`} aria-hidden="true" />
                      <h4>{column.title}</h4>
                      <span className="board-column-count">{columnIssues.length}</span>
                    </div>
                    <div className="board-column-cards">
                      {columnIssues.map((issue, index) => (
                        <IssueCard
                          key={issue.id}
                          issue={issue}
                          projectId={projectId!}
                          assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                          onMoveUp={index > 0 ? () => moveIssue(issue.id, columnIssues[index - 1].id, 'before') : undefined}
                          onMoveDown={index < columnIssues.length - 1 ? () => moveIssue(issue.id, columnIssues[index + 1].id, 'after') : undefined}
                          moveUpDisabled={allIssuesQuery.isPending}
                          moveDownDisabled={allIssuesQuery.isPending}
                          isMoving={rankMutation.isPending || boardMove.isPending}
                          draggable={!rankMutation.isPending && !boardMove.isPending}
                          isDragging={draggingIssue === issue.id}
                          onDragStart={(event) => {
                            draggedIssueId.current = issue.id
                            setDraggingIssue(issue.id)
                            if (event.dataTransfer) {
                              event.dataTransfer.effectAllowed = 'move'
                              event.dataTransfer.setData('text/plain', issue.id)
                            }
                          }}
                          onDragEnd={() => {
                            draggedIssueId.current = null
                            setDraggingIssue(null)
                          }}
                        />
                      ))}
                      {columnIssues.length === 0 && <p className="board-column-empty">No issues</p>}
                    </div>
                  </section>
                )
              })}
            </div>
          )}
          {issues.length === 0 && (
            <div className="board-empty-note">
              <span aria-hidden="true">✦</span>
              <p>No issues in this view yet.</p>
              <span>Choose another sprint or add issues to this project.</span>
            </div>
          )}
        </section>
      )}
    </ProjectWorkspace>
  )
}

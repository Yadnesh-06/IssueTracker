import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, pointerWithin, rectIntersection,
  useSensor, useSensors, type CollisionDetection, type DragEndEvent,
} from '@dnd-kit/core'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'

import { getProjectIssues, type IssueListItem, type IssueStatus } from '../../api/issues'
import { completeSprint, getProjectSprints, startSprint, type Sprint } from '../../api/sprints'
import { ProjectWorkspace } from '../projects/ProjectWorkspace'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { useProject } from '../projects/useProject'
import { BoardColumn } from './BoardColumn'
import { useBoardDrag } from './useBoardDrag'
import { useBoardMove } from './useBoardMove'
import type { BoardDestination } from './planBoardMove'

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

const detectDrop: CollisionDetection = (args) => {
  const laneId = args.active.data.current?.laneId
  const inLane = {
    ...args,
    droppableContainers: args.droppableContainers.filter((container) => container.data.current?.laneId === laneId),
  }
  const targets = args.pointerCoordinates ? pointerWithin(inLane) : rectIntersection(inLane)
  targets.sort((left, right) =>
    Number(String(right.id).startsWith('card:')) - Number(String(left.id).startsWith('card:')),
  )
  const target = targets[0]
  const rect = target && args.droppableRects.get(target.id)
  if (target && rect && String(target.id).startsWith('card:')) {
    const y = args.pointerCoordinates?.y ?? args.collisionRect.top + args.collisionRect.height / 2
    target.data = { ...target.data, placement: y > rect.top + rect.height / 2 ? 'after' : 'before' }
  }
  return targets
}

export function BoardPage() {
  const { projectId } = useParams()
  return <ProjectBoard key={projectId} projectId={projectId} />
}

function ProjectBoard({ projectId }: { projectId: string | undefined }) {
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
  const activeSelected = scope === 'active' || scope === activeSprint?.id
  const effectiveScope = activeSelected ? (activeSprint ? 'active' : 'all') : scope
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
    queryFn: ({ signal }) => getProjectIssues({ projectId: projectId! }, signal),
    enabled: Boolean(project),
  })
  const issuesQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: sprintFilter ?? 'all' }],
    queryFn: ({ signal }) => getProjectIssues({ projectId: projectId!, sprint: sprintFilter }, signal),
    enabled: Boolean(project) && !sprintsQuery.isPending,
  })
  const move = useBoardMove()
  const orderedIssues = useMemo(() => byRank(issuesQuery.data ?? EMPTY_ISSUES), [issuesQuery.data])
  const drag = useBoardDrag(orderedIssues, allIssuesQuery.data ?? EMPTY_ISSUES, move, async () => {
    await queryClient.invalidateQueries(
      { queryKey: ['issues', { project: projectId }] },
      { throwOnError: true },
    )
  })
  const issues = drag.issues
  const [activeId, setActiveId] = useState<string | null>(null)
  const activeIssue = issues.find((issue) => issue.id === activeId)
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor),
  )
  const locked = drag.saving || drag.needsRefresh || lifecycle.isPending ||
    !allIssuesQuery.isSuccess || !issuesQuery.isSuccess
  const controlsLocked = drag.saving || drag.needsRefresh || Boolean(activeId)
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

  function endDrag({ active, over, collisions }: DragEndEvent) {
    setActiveId(null)
    const issueId = String(active.id)
    const lane = lanes.find((item) => item.issues.some((issue) => issue.id === issueId))
    if (!over || !lane) {
      drag.cancel()
      return
    }

    const anchor = lane.issues.find((issue) => over.id === `card:${issue.id}`)
    const column = columns.find(({ status }) => over.id === `column:${lane.id}:${status}`)
    if (anchor) {
      const placement = collisions?.[0]?.data?.placement === 'after' ? 'after' : 'before'
      void drag.drop(issueId, { status: anchor.status, anchorId: anchor.id, placement }, lane.issues)
    } else if (column) {
      void drag.drop(issueId, { status: column.status }, lane.issues)
    } else {
      drag.cancel()
    }
  }

  function reorder(issueId: string, destination: BoardDestination, laneIssues: IssueListItem[]) {
    drag.start()
    void drag.drop(issueId, destination, laneIssues)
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
            <select value={effectiveScope} disabled={lifecycle.isPending || controlsLocked} onChange={(event) => setScope(event.target.value)}>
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
              disabled={lifecycle.isPending || controlsLocked}
              onClick={() => lifecycle.mutate(selectedSprint)}>
              {selectedSprint.state === 'planned' ? 'Start Sprint' : 'Complete Sprint'}
            </button>
          )}
          <label className="board-control">
            <span>Group by</span>
            <select value={groupBy} disabled={controlsLocked} onChange={(event) => setGroupBy(event.target.value as 'none' | 'assignee')}>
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
        <div className="workspace-inline-error" role="alert">Sprint data couldn’t be loaded.</div>
      )}
      {issuesQuery.isError && (
        <div className="workspace-inline-error" role="alert">
          We couldn’t load board issues.
          <button type="button" onClick={() => void issuesQuery.refetch()}>Try again</button>
        </div>
      )}
      {allIssuesQuery.isError && !issuesQuery.isError && !drag.needsRefresh && (
        <div className="workspace-inline-error" role="alert">
          Couldn’t load the project issue order.
          <button type="button" onClick={() => void allIssuesQuery.refetch()}>Try again</button>
        </div>
      )}
      {drag.error && <div className="workspace-inline-error" role="alert">{drag.error}</div>}
      {drag.needsRefresh && (
        <div className="workspace-inline-error" role="alert">
          Could not refresh the saved board.
          <button type="button" disabled={drag.saving} onClick={() => void drag.retry()}>Refresh board</button>
        </div>
      )}
      {drag.saving && <p role="status">Updating board…</p>}
      {issuesQuery.isPending ? (
        <div className="workspace-state board-loading" role="status">Loading board issues…</div>
      ) : (!issuesQuery.isError || drag.saving || drag.needsRefresh) && (
        <DndContext sensors={sensors} collisionDetection={detectDrop}
          onDragStart={({ active }) => {
            drag.start()
            setActiveId(String(active.id))
          }}
          onDragCancel={() => {
            drag.cancel()
            setActiveId(null)
          }}
          onDragEnd={endDrag}>
          <section className="board-surface" aria-label="Issue board">
            {lanes.map((lane) => (
              <div className={groupBy === 'assignee' ? 'board-lane' : undefined} key={lane.id}>
                {groupBy === 'assignee' && (
                  <div className="board-lane-heading">
                    <span className="board-lane-avatar" aria-hidden="true">
                      {lane.id === 'unassigned' ? '—' : lane.label.slice(0, 1).toUpperCase()}
                    </span>
                    <h3>{lane.label}</h3>
                    <span>{lane.issues.length} {lane.issues.length === 1 ? 'issue' : 'issues'}</span>
                  </div>
                )}
                <div className={groupBy === 'assignee' ? 'board-columns' : 'board-columns board-columns-single'}>
                  {columns.map((column) => (
                    <BoardColumn key={column.status} column={column} laneId={lane.id} laneLabel={lane.label}
                      issues={lane.issues.filter((issue) => issue.status === column.status)}
                      projectId={projectId!} locked={locked} activeId={activeId}
                      nameOf={assignees.nameOf}
                      onReorder={(id, destination) => reorder(id, destination, lane.issues)} />
                  ))}
                </div>
              </div>
            ))}
            {issues.length === 0 && (
              <div className="board-empty-note">
                <span aria-hidden="true">✦</span>
                <p>No issues in this view yet.</p>
                <span>Choose another sprint or add issues to this project.</span>
              </div>
            )}
          </section>
          <DragOverlay dropAnimation={null}>
            {activeIssue && <div className="issue-card">{activeIssue.key} {activeIssue.title}</div>}
          </DragOverlay>
        </DndContext>
      )}
    </ProjectWorkspace>
  )
}

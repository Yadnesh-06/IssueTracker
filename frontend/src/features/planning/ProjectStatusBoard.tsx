import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, pointerWithin, rectIntersection,
  useDraggable, useDroppable, useSensor, useSensors, type CollisionDetection, type DragEndEvent,
} from '@dnd-kit/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { issueStatuses, type IssueListItem } from '../../api/issues'
import { WorkError } from '../../components/WorkError'
import { IssueTypeBadge } from '../issues/IssueBadges'
import { listProjectBoardIssues, projectBoardAdapter, type BoardAdapter, type IssueStatus } from './planningAdapters'
import { useBoardDrag } from './useBoardDrag'

const statuses = Object.keys(issueStatuses) as IssueStatus[]
const detectDrop: CollisionDetection = (args) =>
  args.pointerCoordinates ? pointerWithin(args) : rectIntersection(args)

function IssueCard({ issue, locked, canReorder }: {
  issue: IssueListItem
  locked: boolean
  canReorder: boolean
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging } = useDraggable({
    id: issue.id,
    disabled: locked,
  })
  const { setNodeRef: setDropRef, isOver } = useDroppable({ id: `before:${issue.id}`, disabled: locked || !canReorder })
  return (
    <li ref={setDropRef} className="work-board-card" data-over={isOver}>
      <div ref={setNodeRef} className="work-board-card-content" data-dragging={isDragging}>
        <Link className="work-issue-title" to={`/issues/${encodeURIComponent(issue.id)}`}>
          <span className="work-key">{issue.key}</span>
          {issue.title}
        </Link>
        <div className="work-board-card-actions">
          <IssueTypeBadge type={issue.type} />
          <button ref={setActivatorNodeRef} type="button" className="work-board-handle"
            {...attributes} {...listeners} disabled={locked} aria-label={`Move ${issue.key}`}>
            Move
          </button>
        </div>
      </div>
    </li>
  )
}

function StatusColumn({ status, issues, locked, canReorder }: {
  status: IssueStatus
  issues: IssueListItem[]
  locked: boolean
  canReorder: boolean
}) {
  const { setNodeRef, isOver } = useDroppable({ id: status, disabled: locked })
  return (
    <section ref={setNodeRef} aria-label={issueStatuses[status]} className="work-panel work-board-column" data-over={isOver}>
      <h3>{issueStatuses[status]}</h3>
      {issues.length === 0 ? <p>No issues</p> : (
        <ul>{issues.map((issue) => <IssueCard key={issue.id} issue={issue} locked={locked} canReorder={canReorder} />)}</ul>
      )}
    </section>
  )
}

export function StatusBoard({ issues, adapter, reconcile }: {
  issues: IssueListItem[]
  adapter: BoardAdapter
  reconcile: () => Promise<void>
}) {
  const drag = useBoardDrag(issues, adapter, reconcile)
  const [activeId, setActiveId] = useState<string | null>(null)
  const active = drag.issues.find(({ id }) => id === activeId)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }), useSensor(KeyboardSensor))
  const locked = drag.saving || drag.needsRefresh

  function end({ active, over }: DragEndEvent) {
    setActiveId(null)
    const issueId = String(active.id)
    const targetId = String(over?.id)
    const status = statuses.find((value) => value === targetId)
    const anchor = targetId.startsWith('before:') && issues.find(({ id }) => id === targetId.slice(7))
    if (status) void drag.drop(issueId, { status })
    else if (anchor) void drag.drop(issueId, { status: anchor.status, beforeIssueId: anchor.id })
    else drag.cancel()
  }

  return (
    <>
      {drag.error && <p role="alert" className="work-error">{drag.error}</p>}
      {drag.needsRefresh && (
        <div role="alert" className="work-error">
          <p>Could not refresh the board. Refresh before moving another issue.</p>
          <button type="button" disabled={drag.saving} onClick={() => void drag.retry()}>Refresh board</button>
        </div>
      )}
      {drag.saving && <p role="status">Updating board…</p>}
      <DndContext sensors={sensors} collisionDetection={detectDrop}
        onDragStart={({ active }) => {
          drag.start()
          setActiveId(String(active.id))
        }}
        onDragCancel={() => {
          drag.cancel()
          setActiveId(null)
        }}
        onDragEnd={end}>
        <div className="work-board-columns">
          {statuses.map((status) => (
            <StatusColumn key={status} status={status} issues={drag.issues.filter((issue) => issue.status === status)}
              locked={locked} canReorder={Boolean(adapter.reorder)} />
          ))}
        </div>
        <DragOverlay dropAnimation={null}>
          {active && <div className="work-board-card">{active.key} {active.title}</div>}
        </DragOverlay>
      </DndContext>
    </>
  )
}

export function ProjectStatusBoard({ projectId }: { projectId: string }) {
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ['project-status-board', projectId],
    queryFn: ({ signal }) => listProjectBoardIssues(projectId, signal),
  })

  async function reconcile() {
    void cache.invalidateQueries({ queryKey: ['issues'] })
    void cache.invalidateQueries({ queryKey: ['issue'] })
    await query.refetch({ throwOnError: true })
  }

  return (
    <section className="work-project-board" aria-label="Project issue status board">
      <h2>Project issue status</h2>
      <p>Shows all project issues. Move an issue between columns to update its status. Rank changes are unavailable.</p>
      {query.isPending && <p role="status" className="work-panel work-state">Loading project issues…</p>}
      {query.isError && !query.data && (
        <WorkError error={query.error} fallback="Unable to load project issues." retry={() => void query.refetch()} />
      )}
      {query.data && <StatusBoard issues={query.data} adapter={projectBoardAdapter} reconcile={reconcile} />}
    </section>
  )
}

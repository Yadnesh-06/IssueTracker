import { useDraggable, useDroppable } from '@dnd-kit/core'

import type { IssueListItem, IssueStatus } from '../../api/issues'
import { IssueCard } from './IssueCard'
import type { BoardDestination } from './planBoardMove'

function DraggableCard({ issue, locked, laneId, ...props }: Parameters<typeof IssueCard>[0] & {
  locked: boolean
  laneId: string
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging } =
    useDraggable({ id: issue.id, disabled: locked, data: { laneId } })
  const { setNodeRef: setDropRef, isOver } =
    useDroppable({ id: `card:${issue.id}`, disabled: locked, data: { laneId } })
  return (
    <div ref={setDropRef} className={isOver ? 'board-column-droppable' : undefined}>
      <div ref={setNodeRef} className={isDragging ? 'issue-card-dragging' : undefined}>
        <IssueCard {...props} issue={issue} dragHandle={
          <button type="button" ref={setActivatorNodeRef} className="work-board-handle"
            {...attributes} {...listeners} disabled={locked}
            aria-label={`Move ${issue.key}`}>
            Move
          </button>
        } />
      </div>
    </div>
  )
}

export function BoardColumn({ column, laneId, laneLabel, issues, projectId, locked, activeId, nameOf, onReorder }: {
  column: { status: IssueStatus; title: string; color: string }
  laneId: string
  laneLabel: string
  issues: IssueListItem[]
  projectId: string
  locked: boolean
  activeId: string | null
  nameOf: (id: string | null) => string | null | undefined
  onReorder: (id: string, destination: BoardDestination) => void
}) {
  const { setNodeRef, isOver } =
    useDroppable({ id: `column:${laneId}:${column.status}`, disabled: locked, data: { laneId } })
  return (
    <section ref={setNodeRef}
      className={`board-column${isOver ? ' board-column-droppable' : ''}`}
      aria-label={laneLabel ? `${laneLabel}, ${column.title}` : column.title}>
      <div className="board-column-heading">
        <span className={`board-status-dot board-status-${column.color}`} aria-hidden="true" />
        <h4>{column.title}</h4>
        <span className="board-column-count">{issues.length}</span>
      </div>
      <div className="board-column-cards">
        {issues.map((issue, index) => (
          <DraggableCard key={issue.id} issue={issue} projectId={projectId} laneId={laneId}
            assigneeName={nameOf(issue.assignee_id) ?? undefined}
            locked={locked}
            isMoving={locked || Boolean(activeId)}
            onMoveUp={index > 0 ? () => onReorder(issue.id, {
              status: column.status, anchorId: issues[index - 1].id,
            }) : undefined}
            onMoveDown={index < issues.length - 1 ? () => onReorder(issue.id, {
              status: column.status, anchorId: issues[index + 1].id, placement: 'after',
            }) : undefined} />
        ))}
        {issues.length === 0 && <p className="board-column-empty">No issues</p>}
      </div>
    </section>
  )
}

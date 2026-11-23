import { Link } from 'react-router-dom'
import type { DraggableSyntheticListeners } from '@dnd-kit/core'
import type { IssueListItem } from '../../api/issues'
import type { IssueStatus } from '../../api/issues'

const statusLabels: Record<IssueStatus, string> = {
  todo: 'To Do',
  in_progress: 'In Progress',
  in_review: 'In Review',
  done: 'Done',
}

interface IssueCardProps {
  issue: IssueListItem
  projectId: string
  assigneeName?: string
  compact?: boolean
  onMoveUp?: () => void
  onMoveDown?: () => void
  moveUpDisabled?: boolean
  moveDownDisabled?: boolean
  isMoving?: boolean
  dragHandle?: React.ReactNode
  dragRef?: (element: HTMLElement | null) => void
  dragListeners?: DraggableSyntheticListeners
  isDragging?: boolean
}

export function IssueCard({
  issue,
  projectId,
  assigneeName,
  compact = false,
  onMoveUp,
  onMoveDown,
  moveUpDisabled = false,
  moveDownDisabled = false,
  isMoving = false,
  dragHandle,
  dragRef,
  dragListeners,
  isDragging = false,
}: IssueCardProps) {
  const typeLabel = issue.type === 'bug' ? 'Bug' : issue.type === 'story' ? 'Story' : 'Task'
  const initials = assigneeName
    ?.split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.slice(0, 1).toUpperCase())
    .join('')

  return (
    <article ref={dragRef}
      className={`${compact ? 'issue-card issue-card-compact' : 'issue-card'}${dragListeners ? ' issue-card-draggable' : ''}${isDragging ? ' issue-card-dragging' : ''}`}
      {...dragListeners}
      tabIndex={dragListeners ? 0 : undefined}
      aria-roledescription={dragListeners ? 'draggable issue' : undefined}
      aria-label={dragListeners ? `Draggable issue ${issue.key}: ${issue.title}` : undefined}>
      <div className="issue-card-topline">
        <Link className="issue-key issue-card-link" to={`/issues/${issue.id}`}>{issue.key}</Link>
        <span className={`issue-type issue-type-${issue.type}`}>{typeLabel}</span>
      </div>
      <h3>
        <Link className="issue-card-link" to={`/projects/${projectId}/issues/${issue.id}`}>
          {issue.title}
        </Link>
      </h3>
      {issue.parent_id && issue.parent_key && (
        <p className="issue-parent-label">
          <span aria-hidden="true">↳</span> Subtask of <strong>{issue.parent_key}</strong>
        </p>
      )}
      <div className="issue-card-footer">
        <span className={`issue-status-tag issue-status-${issue.status}`}>
          {statusLabels[issue.status]}
        </span>
        <span className={`issue-priority issue-priority-${issue.priority}`}>
          <span aria-hidden="true">●</span>
          {issue.priority === 'none'
            ? 'No priority'
            : `${issue.priority.slice(0, 1).toUpperCase()}${issue.priority.slice(1)}`}
        </span>
        {assigneeName ? (
          <span className="assignee-chip" title={assigneeName}>
            <span className="assignee-avatar" aria-hidden="true">{initials || '?'}</span>
            <span>{assigneeName}</span>
          </span>
        ) : (
          <span className="assignee-unassigned">Unassigned</span>
        )}
      </div>
      {(onMoveUp || onMoveDown) && (
        <div className="issue-card-rank-controls" aria-label={`Reorder ${issue.key}`}>
          <button
            type="button"
            aria-label={`Move ${issue.key} up`}
            title="Move up"
            disabled={!onMoveUp || moveUpDisabled || isMoving}
            onClick={onMoveUp}
          >
            ↑
          </button>
          <button
            type="button"
            aria-label={`Move ${issue.key} down`}
            title="Move down"
            disabled={!onMoveDown || moveDownDisabled || isMoving}
            onClick={onMoveDown}
          >
            ↓
          </button>
        </div>
      )}
      {dragHandle}
      <span className="sr-only">Status: {statusLabels[issue.status]}</span>
    </article>
  )
}

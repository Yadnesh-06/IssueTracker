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
  assigneeName?: string
  compact?: boolean
}

export function IssueCard({ issue, assigneeName, compact = false }: IssueCardProps) {
  const typeLabel = issue.type === 'bug' ? 'Bug' : issue.type === 'story' ? 'Story' : 'Task'
  const initials = assigneeName
    ?.split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.slice(0, 1).toUpperCase())
    .join('')

  return (
    <article className={compact ? 'issue-card issue-card-compact' : 'issue-card'}>
      <div className="issue-card-topline">
        <span className="issue-key">{issue.key}</span>
        <span className={`issue-type issue-type-${issue.type}`}>{typeLabel}</span>
      </div>
      <h3>{issue.title}</h3>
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
      <span className="sr-only">Status: {statusLabels[issue.status]}</span>
    </article>
  )
}

import { issuePriorities, issueStatuses, issueTypes, type IssueListItem } from '../../api/issues'

export function IssueTypeBadge({ type }: { type: IssueListItem['type'] }) {
  return <span className="work-badge work-type" data-value={type}>
    <span aria-hidden="true">{issueTypes[type][0]}</span>{issueTypes[type]}
  </span>
}

export function IssueStatusBadge({ status }: { status: IssueListItem['status'] }) {
  return <span className="work-badge work-status" data-value={status}>{issueStatuses[status]}</span>
}

export function IssuePriorityBadge({ priority }: { priority: IssueListItem['priority'] }) {
  return <span className="work-badge work-priority" data-value={priority}>{issuePriorities[priority]}</span>
}

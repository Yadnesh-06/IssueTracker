import type { IssueListItem, IssueStatus } from '../../api/issues'
import { getRankNeighbors, getRankNeighborsAtEnd } from './rankNeighbors'

export interface BoardDestination {
  status: IssueStatus
  anchorId?: string
  placement?: 'before' | 'after'
}

export function planBoardMove(
  issues: IssueListItem[],
  projectIssues: IssueListItem[],
  issueId: string,
  destination: BoardDestination,
  laneIssues: IssueListItem[],
) {
  const issue = issues.find((item) => item.id === issueId)
  const current = projectIssues.find((item) => item.id === issueId)
  if (!issue || current?.status !== issue.status || current.rank !== issue.rank) return
  if (!laneIssues.some((item) => item.id === issueId) || destination.anchorId === issueId) return

  const column = laneIssues.filter((item) => item.status === destination.status)
  const remaining = column.filter((item) => item.id !== issueId)
  const placement = destination.placement ?? 'before'
  const anchorIndex = remaining.findIndex((item) => item.id === destination.anchorId)
  if (destination.anchorId && anchorIndex < 0) return

  const index = destination.anchorId
    ? anchorIndex + (placement === 'after' ? 1 : 0)
    : remaining.length
  if (issue.status === destination.status && column.indexOf(issue) === index) return

  const anchor = remaining[index] ?? remaining.at(-1)
  const neighbors = anchor
    ? getRankNeighbors(projectIssues, issueId, anchor.id, remaining[index] ? 'before' : 'after')
    : getRankNeighborsAtEnd(projectIssues, issueId)
  if (!neighbors) return

  const preview = issues.filter((item) => item.id !== issueId)
  const beforeId = remaining[index]?.id
  const insertAt = beforeId ? preview.findIndex((item) => item.id === beforeId) : preview.length
  preview.splice(insertAt, 0, { ...issue, status: destination.status })
  return { issue, neighbors, preview }
}

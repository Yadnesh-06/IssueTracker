import type { IssueListItem, RankNeighbors } from '../../api/issues'

export function getRankNeighbors(
  allIssues: IssueListItem[],
  movingIssueId: string,
  targetIssueId: string,
  placement: 'before' | 'after',
): RankNeighbors | null {
  const ordered = allIssues
    .filter((issue) => issue.id !== movingIssueId)
    .sort((left, right) => (left.rank < right.rank ? -1 : left.rank > right.rank ? 1 : 0))
  const targetIndex = ordered.findIndex((issue) => issue.id === targetIssueId)

  if (targetIndex < 0) return null

  if (placement === 'before') {
    return {
      after_id: ordered[targetIndex - 1]?.id ?? null,
      before_id: targetIssueId,
    }
  }

  return {
    after_id: targetIssueId,
    before_id: ordered[targetIndex + 1]?.id ?? null,
  }
}

export function getRankNeighborsAtEnd(
  allIssues: IssueListItem[],
  movingIssueId: string,
): RankNeighbors {
  const ordered = allIssues
    .filter((issue) => issue.id !== movingIssueId)
    .sort((left, right) => (left.rank < right.rank ? -1 : left.rank > right.rank ? 1 : 0))

  return {
    after_id: ordered.at(-1)?.id ?? null,
    before_id: null,
  }
}

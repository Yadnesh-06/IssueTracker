import { useQueryClient } from '@tanstack/react-query'

import {
  rankIssue,
  updateIssueStatus,
  type IssueListItem,
  type IssueStatus,
  type RankNeighbors,
} from '../../api/issues'
import { refreshIssueActivityAfterIssueUpdate } from '../issues/activityRefresh'

export function useBoardMove() {
  const queryClient = useQueryClient()

  async function changeStatus(id: string, status: IssueStatus) {
    try {
      const saved = await updateIssueStatus(id, status)
      if (saved?.id !== id || saved.status !== status) {
        throw new Error('Unexpected issue status response.')
      }
    } finally {
      refreshIssueActivityAfterIssueUpdate(queryClient, id)
    }
  }

  return async (issue: IssueListItem, status: IssueStatus, neighbors: RankNeighbors) => {
    const statusChanged = status !== issue.status
    try {
      if (statusChanged) await changeStatus(issue.id, status)

      try {
        const saved = await rankIssue(issue.id, neighbors)
        if (saved?.id !== issue.id || !saved.rank) throw new Error('Unexpected rank response.')
      } catch (error) {
        if (statusChanged) {
          try {
            await changeStatus(issue.id, issue.status)
          } catch {
            throw new Error('The move failed and the previous status could not be confirmed.', { cause: error })
          }
        }
        throw error
      }
    } finally {
      void queryClient.invalidateQueries({ queryKey: ['issue', issue.id] })
    }
  }
}

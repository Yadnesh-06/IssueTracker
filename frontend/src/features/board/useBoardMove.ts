import { useMutation, useQueryClient, type QueryKey } from '@tanstack/react-query'

import {
  rankIssue,
  updateIssueStatus,
  type IssueListItem,
  type IssueStatus,
  type RankNeighbors,
} from '../../api/issues'
import { refreshIssueActivityAfterIssueUpdate } from '../issues/activityRefresh'

interface BoardMoveRequest extends RankNeighbors {
  issue: IssueListItem
  status: IssueStatus
}

export function useBoardMove(projectId: string | undefined) {
  const queryClient = useQueryClient()
  const projectIssuesKey: QueryKey = ['issues', { project: projectId }]

  return useMutation({
    mutationFn: async ({ issue, status, ...neighbors }: BoardMoveRequest) => {
      const statusChanged = status !== issue.status
      if (statusChanged) {
        await updateIssueStatus(issue.id, status)
        refreshIssueActivityAfterIssueUpdate(queryClient, issue.id)
      }

      try {
        const ranked = await rankIssue(issue.id, neighbors)
        return { ...ranked, status }
      } catch (rankError) {
        if (statusChanged) {
          try {
            await updateIssueStatus(issue.id, issue.status)
            refreshIssueActivityAfterIssueUpdate(queryClient, issue.id)
          } catch {
            throw new Error(
              'Rank update failed and the status rollback request also failed.',
              { cause: rankError },
            )
          }
        }
        throw rankError
      }
    },
    onMutate: async ({ issue, status }) => {
      await queryClient.cancelQueries({ queryKey: projectIssuesKey })
      const snapshots = queryClient.getQueriesData<IssueListItem[]>({
        queryKey: projectIssuesKey,
      })
      for (const [key] of snapshots) {
        queryClient.setQueryData<IssueListItem[]>(key, (items) =>
          items?.map((item) =>
            item.id === issue.id ? { ...item, status } : item,
          ),
        )
      }
      return { snapshots }
    },
    onError: (_error, _request, context) => {
      for (const [key, data] of context?.snapshots ?? []) {
        queryClient.setQueryData(key, data)
      }
    },
    onSuccess: ({ rank, id }) => {
      const queries = queryClient.getQueriesData<IssueListItem[]>({
        queryKey: projectIssuesKey,
      })
      for (const [key] of queries) {
        queryClient.setQueryData<IssueListItem[]>(key, (items) =>
          items?.map((item) => (item.id === id ? { ...item, rank } : item)),
        )
      }
    },
    onSettled: async () => {
      if (!projectId) return
      await queryClient.invalidateQueries({ queryKey: projectIssuesKey })
    },
  })
}

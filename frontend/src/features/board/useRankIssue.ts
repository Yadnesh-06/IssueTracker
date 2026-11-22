import { useMutation, useQueryClient } from '@tanstack/react-query'

import { rankIssue, type RankNeighbors } from '../../api/issues'

interface RankIssueRequest extends RankNeighbors {
  issueId: string
}

export function useRankIssue(projectId: string | undefined) {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ issueId, ...neighbors }: RankIssueRequest) =>
      rankIssue(issueId, neighbors),
    onSettled: async () => {
      if (!projectId) return
      await queryClient.invalidateQueries({
        queryKey: ['issues', { project: projectId }],
      })
    },
  })
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../api/ApiError'
import {
  getIssueWatchers,
  unwatchIssue,
  watchIssue,
} from '../api/notifications'

interface WatchControlProps {
  issueId: string
}

export function WatchControl({ issueId }: WatchControlProps) {
  const queryClient = useQueryClient()
  const queryKey = ['watchers', issueId]

  const {
    data,
    isPending,
    isError,
  } = useQuery({
    queryKey,
    queryFn: () => getIssueWatchers(issueId),
  })

  const mutation = useMutation({
    mutationFn: async () => {
      if (data?.watching) {
        await unwatchIssue(issueId)
      } else {
        await watchIssue(issueId)
      }
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey })
    },
    onError: async (error) => {
      if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
        await queryClient.resetQueries({ queryKey, exact: true })
      }
    },
  })

  if (isPending) {
    return <span>Loading watch status...</span>
  }

  if (isError || !data) {
    return <span>Unable to load watch status</span>
  }

  return (
    <span>
      <button
        type="button"
        disabled={mutation.isPending}
        onClick={() => mutation.mutate()}
        aria-label={
          data.watching ? 'Unwatch issue' : 'Watch issue'
        }
      >
        {mutation.isPending
          ? 'Updating...'
          : data.watching
            ? 'Unwatch'
            : 'Watch'}
      </button>

      {mutation.isError && (
        <span role="alert">
          Unable to update watch status.
        </span>
      )}
    </span>
  )
}

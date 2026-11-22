import { ApiError } from '../../api/ApiError'
import { getIssue } from '../../api/issues'

export function issueDetailQuery(id: string) {
  return {
    queryKey: ['issue', id],
    queryFn: ({ signal }: { signal: AbortSignal }) => getIssue(id, signal),
    refetchOnMount: 'always' as const,
    retry: (count: number, error: Error) =>
      count < 1 && !(error instanceof ApiError && error.status < 500),
  }
}

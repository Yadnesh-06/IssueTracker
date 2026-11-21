import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'

import { getUsersByIds } from '../../api/users'

export function useAssigneeNames(ids: string[]) {
  const userIds = useMemo(() => [...new Set(ids)].sort(), [ids])
  const usersQuery = useQuery({
    queryKey: ['users', 'batch', userIds],
    queryFn: () => getUsersByIds(userIds),
    enabled: userIds.length > 0,
    staleTime: 5 * 60_000,
  })
  const names = new Map(
    (usersQuery.data ?? []).map((user) => [
      user.id,
      user.display_name || user.username || 'Deleted user',
    ]),
  )

  return {
    isLoading: usersQuery.isPending && userIds.length > 0,
    nameOf: (id: string | null) => (id ? names.get(id) || 'Deleted user' : null),
  }
}

import { useQuery } from '@tanstack/react-query'
import { searchUsers } from '../api/users'

export function useUsers(query: string, limit = 10) {
  const searchTerm = query.trim()
  const isValidSearch =
    searchTerm.length >= 2 && searchTerm.length <= 64
  const isValidLimit = Number.isInteger(limit) &&
    limit >= 1 &&
    limit <= 20

  return useQuery({
    queryKey: ['users', 'search', searchTerm, limit],
    queryFn: ({ signal }) => searchUsers(searchTerm, signal, limit),
    enabled: isValidSearch && isValidLimit,
    staleTime: 30_000,
    retry: false,
  })
}

import { useQuery } from '@tanstack/react-query'
import { apiFetch } from '../api/client'

export interface UserSearchResult {
  id: string
  username: string
  display_name: string | null
}

interface UserSearchResponse {
  users: UserSearchResult[]
}

export function useUsers(query: string, limit = 10) {
  const searchTerm = query.trim()
  const isValidSearch =
    searchTerm.length >= 2 && searchTerm.length <= 64
  const isValidLimit = Number.isInteger(limit) &&
    limit >= 1 &&
    limit <= 20

  return useQuery({
    queryKey: ['users', 'search', searchTerm, limit],
    queryFn: async () => {
      const params = new URLSearchParams({
        q: searchTerm,
        limit: String(limit),
      })

      const response = await apiFetch<UserSearchResponse>(
        `/api/users/search?${params.toString()}`,
      )

      return response.users
    },
    enabled: isValidSearch && isValidLimit,
    staleTime: 30_000,
    retry: false,
  })
}

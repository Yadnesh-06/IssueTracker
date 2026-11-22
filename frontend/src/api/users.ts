import { apiFetch } from './client'

export interface UserSummary {
  id: string
  username?: string | null
  display_name?: string | null
  status?: string
}

interface UserBatchResponse {
  users: UserSummary[]
}

export async function getUsersByIds(ids: string[], signal?: AbortSignal): Promise<UserSummary[]> {
  const uniqueIds = [...new Set(ids)].sort()
  const groups: string[][] = []

  for (let index = 0; index < uniqueIds.length; index += 100) {
    groups.push(uniqueIds.slice(index, index + 100))
  }

  const responses = await Promise.all(
    groups.map((userIds) =>
      apiFetch<UserBatchResponse>('/api/users/batch', {
        method: 'POST',
        body: JSON.stringify({ user_ids: userIds }),
        signal,
      }),
    ),
  )

  return responses.flatMap((response) => response.users)
}


export interface UserSearchResult {
  id: string
  username: string
  display_name: string | null
}

export async function searchUsers(query: string, signal?: AbortSignal, limit = 10) {
  const params = new URLSearchParams({ q: query, limit: String(limit) })
  const response = await apiFetch<{ users: UserSearchResult[] }>(
    `/api/users/search?${params}`,
    { signal },
  )
  return response.users
}

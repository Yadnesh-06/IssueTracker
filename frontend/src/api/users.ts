import { apiFetch } from './client'

export interface UserSummary {
  id: string
  username?: string
  display_name?: string
  status: string
}

interface UserBatchResponse {
  users: UserSummary[]
}

export async function getUsersByIds(ids: string[]): Promise<UserSummary[]> {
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
      }),
    ),
  )

  return responses.flatMap((response) => response.users)
}

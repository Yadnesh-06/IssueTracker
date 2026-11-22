import { apiFetch } from './client'
import type { User } from './auth_frontend'

export type UserProfile = User & {
  bio: string | null
  job_title: string | null
  profile_picture_url: string | null
}

export interface UserProfileUpdate {
  display_name: string | null
  bio: string | null
  job_title: string | null
}

export function updateUserProfile(data: UserProfileUpdate): Promise<UserProfile> {
  return apiFetch<UserProfile>('/api/users/me', {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export function uploadProfilePicture(file: File): Promise<UserProfile> {
  const body = new FormData()
  body.append('file', file)

  return apiFetch<UserProfile>('/api/users/me/profile-picture', {
    method: 'PUT',
    body,
  })
}

export function deleteProfilePicture(): Promise<UserProfile> {
  return apiFetch<UserProfile>('/api/users/me/profile-picture', {
    method: 'DELETE',
  })
}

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

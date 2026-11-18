import { apiFetch } from './client'
import {
  clearAccessToken,
  setAccessToken,
} from './tokenStore'

export interface User {
  id: string
  username: string
  email: string | null
  display_name: string | null
  status: string
  created_at: string
}

export interface LoginCredentials {
  username: string
  password: string
}

export interface RegisterData {
  username: string
  email: string
  password: string
  display_name?: string
}

interface AccessTokenResponse {
  access_token: string
  token_type: string
}

export async function login(
  credentials: LoginCredentials,
): Promise<void> {
  const response = await apiFetch<AccessTokenResponse>(
    '/api/auth/login',
    {
      method: 'POST',
      body: JSON.stringify(credentials),
      skipAuth: true,
      skipRefresh: true,
    },
  )

  setAccessToken(response.access_token)
}

export async function register(
  data: RegisterData,
): Promise<User> {
  return apiFetch<User>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(data),
    skipAuth: true,
    skipRefresh: true,
  })
}

export async function getCurrentUser(): Promise<User> {
  return apiFetch<User>('/api/users/me')
}

export async function logout(): Promise<void> {
  try {
    await apiFetch<void>('/api/auth/logout', {
      method: 'POST',
      skipRefresh: true,
    })
  } finally {
    clearAccessToken()
  }
}

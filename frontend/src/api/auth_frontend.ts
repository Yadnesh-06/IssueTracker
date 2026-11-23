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
  profile_picture_url?: string | null
  status: string
  created_at: string
  bio?: string | null
  job_title?: string | null
}

export type EmailVerificationRequestStatus = 'PENDING' | 'SUCCESS' | 'UNAVAILABLE'
export type RegistrationResponse = User & {
  email_verification_status: EmailVerificationRequestStatus
}

export interface EmailVerificationStatus {
  email_verified: boolean
  verification_status: string
}

export interface MessageResponse {
  message: string
}

export interface ForgotPasswordRequest {
  email: string
}

export interface ResetPasswordRequest {
  token: string
  new_password: string
}

export interface LoginCredentials {
  email: string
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
): Promise<RegistrationResponse> {
  return apiFetch<RegistrationResponse>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(data),
    skipAuth: true,
    skipRefresh: true,
  })
}

export async function getEmailVerificationStatus(): Promise<EmailVerificationStatus> {
  return apiFetch<EmailVerificationStatus>(
    '/api/auth/email-verification-status',
  )
}

export function resendEmailVerification(email: string): Promise<MessageResponse> {
  return apiFetch<MessageResponse>('/api/auth/resend-email-verification', {
    method: 'POST',
    body: JSON.stringify({ email }),
    skipAuth: true,
    skipRefresh: true,
  })
}


export async function forgotPassword(
  data: ForgotPasswordRequest,
): Promise<MessageResponse> {
  return apiFetch<MessageResponse>('/api/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify(data),
    skipAuth: true,
    skipRefresh: true,
  })
}

export async function resetPassword(
  data: ResetPasswordRequest,
): Promise<MessageResponse> {
  return apiFetch<MessageResponse>('/api/auth/reset-password', {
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

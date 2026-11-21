import { useState, type SubmitEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { ApiError } from '../../api/ApiError'
import { resetPassword } from '../../api/auth_frontend'
import { AuthLayout } from './AuthLayout'

export function ResetPasswordPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const token = searchParams.get('token') ?? ''

  const isTokenValid =
    token.length >= 32 && token.length <= 256

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isSubmitted, setIsSubmitted] = useState(false)
  const [isTokenRejected, setIsTokenRejected] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    if (isSubmitting || isSubmitted) return

    setError('')

    if (!isTokenValid || isTokenRejected) {
      setError('This password reset link is invalid.')
      return
    }

    if (password.length < 8 || password.length > 128) {
      setError('Password must be between 8 and 128 characters.')
      return
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setIsSubmitting(true)

    try {
      await resetPassword({
        token,
        new_password: password,
      })

      setPassword('')
      setConfirmPassword('')
      setIsSubmitted(true)

      // Remove the consumed reset token from the current URL.
      setSearchParams(
        (current) => {
          const updated = new URLSearchParams(current)
          updated.delete('token')
          return updated
        },
        { replace: true },
      )
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) {
        setIsTokenRejected(true)
        setPassword('')
        setConfirmPassword('')
      } else if (err instanceof ApiError && err.status === 422) {
        setError('Please check your password and try again.')
      } else {
        setError('Unable to reset your password. Please try again.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-8">
        <h2 className="text-[28px] font-bold tracking-tight text-[#111827]">
          Reset your password
        </h2>

        <p className="mt-2 text-sm leading-6 text-[#798398]">
          Enter and confirm your new password below.
        </p>
      </div>

      {isSubmitted ? (
        <div
          role="status"
          className="rounded-lg border border-[#dce2ed] bg-[#f8f9ff] p-4"
        >
          <p className="text-sm font-semibold text-[#253047]">
            Password reset successful
          </p>

          <p className="mt-2 text-sm leading-6 text-[#798398]">
            Your password has been updated. You can now sign in
            using your new password.
          </p>

          <Link
            to="/login"
            className="mt-5 inline-block font-semibold text-[#5965e9] hover:underline"
          >
            Back to sign in
          </Link>
        </div>
      ) : !isTokenValid || isTokenRejected ? (
        <div className="space-y-4">
          <p role="alert" className="text-sm text-red-700">
            This password reset link is invalid or has expired.
            Please request a new one.
          </p>

          <Link
            to="/forgot-password"
            className="inline-block font-semibold text-[#5965e9] hover:underline"
          >
            Request a new reset link
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label
              htmlFor="reset-password"
              className="mb-2 block text-sm font-medium text-[#253047]"
            >
              New password
            </label>

            <input
              id="reset-password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              required
              disabled={isSubmitting}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your new password"
              className="w-full rounded-lg border border-[#dce2ed] bg-white px-4 py-3 text-sm text-[#111827] outline-none transition placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
            />

            <p className="mt-1 text-xs text-[#8994a8]">
              Must be between 8 and 128 characters.
            </p>
          </div>

          <div>
            <label
              htmlFor="confirm-password"
              className="mb-2 block text-sm font-medium text-[#253047]"
            >
              Confirm new password
            </label>

            <input
              id="confirm-password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              required
              disabled={isSubmitting}
              value={confirmPassword}
              onChange={(event) =>
                setConfirmPassword(event.target.value)
              }
              placeholder="Confirm your new password"
              className="w-full rounded-lg border border-[#dce2ed] bg-white px-4 py-3 text-sm text-[#111827] outline-none transition placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
            />
          </div>

          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4b56d4] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting
              ? 'Resetting password...'
              : 'Reset password'}
          </button>
        </form>
      )}

      {!isSubmitted && (
        <p className="mt-8 text-center text-sm text-[#7b8598]">
          Remember your password?{' '}
          <Link
            to="/login"
            className="font-semibold text-[#5965e9] hover:underline"
          >
            Back to sign in
          </Link>
        </p>
      )}
    </AuthLayout>
  )
}

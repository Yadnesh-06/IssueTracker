import { useState, type SubmitEvent } from 'react'
import { Link } from 'react-router-dom'

import { forgotPassword } from '../../api/auth_frontend'
import { AuthLayout } from './AuthLayout'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [isSubmitted, setIsSubmitted] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    if (isSubmitting) return

    setError('')
    setIsSubmitting(true)

    try {
      await forgotPassword({ email: email.trim() })
      setIsSubmitted(true)
    } catch {
      setError('Unable to process your request. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-8">
        <h2 className="text-[28px] font-bold tracking-tight text-[#111827]">
          Forgot your password?
        </h2>

        <p className="mt-2 text-sm leading-6 text-[#798398]">
          Enter your email address and we'll help you
          reset your password.
        </p>
      </div>

      {isSubmitted ? (
        <div className="space-y-5">
          <div
            role="status"
            className="rounded-lg border border-[#dce2ed] bg-[#f8f9ff] p-4"
          >
            <p className="text-sm font-semibold text-[#253047]">
              Check your email
            </p>
            <p className="mt-2 text-sm leading-6 text-[#798398]">
              If an eligible account exists with this email address,
              password reset instructions will be sent. Please check
              your inbox and spam folder.
            </p>
          </div>

          <button
            type="button"
            onClick={() => {
              setIsSubmitted(false)
              setEmail('')
              setError('')
            }}
            className="w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4b56d4]"
          >
            Try another email
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label
              htmlFor="forgot-email"
              className="mb-2 block text-sm font-medium text-[#253047]"
            >
              Email address
            </label>

            <input
              id="forgot-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@company.com"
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
            {isSubmitting ? 'Submitting...' : 'Continue'}
          </button>
        </form>
      )}

      <p className="mt-8 text-center text-sm text-[#7b8598]">
        Remember your password?{' '}
        <Link
          to="/login"
          className="font-semibold text-[#5965e9] hover:underline"
        >
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  )
}

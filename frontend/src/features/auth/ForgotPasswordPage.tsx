
import { useState, type SubmitEvent } from 'react'
import { Link } from 'react-router-dom'

import { AuthLayout } from './AuthLayout'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [isSubmitted, setIsSubmitted] = useState(false)

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    // Frontend-only for now.
    // The password-reset API will be integrated once the
    // backend team provides the endpoint contract.
    setIsSubmitted(true)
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
              Email address recorded
            </p>
            <p className="mt-2 text-sm leading-6 text-[#798398]">
              Password recovery is not yet connected to the server.
              No reset email has been sent.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setIsSubmitted(false)}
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

          <button
            type="submit"
            className="w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4b56d4] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5965e9]"
          >
            Continue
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

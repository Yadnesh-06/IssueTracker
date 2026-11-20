import { useState, type SubmitEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AuthLayout } from './AuthLayout'
import { useAuth } from '../../auth/useAuth'
import { ApiError } from '../../api/ApiError'

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const registrationSuccessful = (
  location.state as { registered?: boolean } | null
)?.registered === true
  const { login } = useAuth()

  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')

  const from = (
    location.state as { from?: { pathname?: string } } | null
  )?.from?.pathname

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isSubmitting) return

    setError('')
    setIsSubmitting(true)

    try {
      await login({ email: identifier.trim(), password })
      navigate(
        from && from.startsWith('/') && !from.startsWith('//')
          ? from
          : '/projects',
        { replace: true },
      )
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError('Incorrect email, username, or password.')
      } else {
        setError('Unable to sign in. Please try again.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-9">
        <h2 className="text-[28px] font-bold tracking-tight text-[#111827]">
          Welcome back
        </h2>
        <p className="mt-2 text-sm text-[#798398]">
          Sign in to your account to continue.
        </p>
      </div>

      {registrationSuccessful && (
        <div
            role="status"
            className="mb-5 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800"
        >
            Your account has been created successfully.
            You can now sign in.
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <label
            htmlFor="login-identifier"
            className="mb-2 block text-sm font-medium text-[#253047]"
          >
            Email or username
          </label>
          <input
            id="login-identifier"
            type="text"
            autoComplete="username"
            required
            value={identifier}
            onChange={(event) => setIdentifier(event.target.value)}
            placeholder="Enter your email or username"
            className="w-full rounded-lg border border-[#dce2ed] bg-white px-4 py-3 text-sm text-[#111827] outline-none transition placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
          />
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between gap-3">
            <label
              htmlFor="login-password"
              className="text-sm font-medium text-[#253047]"
            >
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-semibold text-[#5965e9] hover:underline"
            >
              Forgot password?
            </Link>
          </div>

          <div className="relative">
            <input
              id="login-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your password"
              className="w-full rounded-lg border border-[#dce2ed] bg-white px-4 py-3 pr-12 text-sm text-[#111827] outline-none transition placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
            />
            <button
              type="button"
              onClick={() => setShowPassword((current) => !current)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-[#8994a8] hover:text-[#5965e9]"
            >
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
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
          className="w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#4b56d4] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5965e9] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting ? 'Signing in...' : 'Sign in'}
        </button>
      </form>

      <p className="mt-8 text-center text-sm text-[#7b8598]">
        Don't have an account?{' '}
        <Link
          to="/register"
          className="font-semibold text-[#5965e9] hover:underline"
        >
          Create account
        </Link>
      </p>
    </AuthLayout>
  )
}
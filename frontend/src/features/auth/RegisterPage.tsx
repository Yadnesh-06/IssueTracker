
import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { register } from '../../api/auth_frontend'
import { ApiError } from '../../api/ApiError'
import { AuthLayout } from './AuthLayout'

export function RegisterPage() {
  const navigate = useNavigate()

  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [registrationSuccessful, setRegistrationSuccessful] =
    useState(false)

  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current

    if (registrationSuccessful && dialog && !dialog.open) {
      dialog.showModal()
    }
  }, [registrationSuccessful])

  const isUsernameValid = /^[A-Za-z0-9_]{3,30}$/.test(username)
  const isPasswordValid =
    password.length >= 8 && password.length <= 128

  function continueToLogin() {
    dialogRef.current?.close()

    navigate('/login', {
      replace: true,
      state: { registered: true },
    })
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    if (isSubmitting || registrationSuccessful) return

    setError('')

    if (!isUsernameValid) {
      setError(
        'Username must be 3–30 characters and contain only letters, numbers, or underscores.',
      )
      return
    }

    if (!isPasswordValid) {
      setError('Password must be between 8 and 128 characters.')
      return
    }

    setIsSubmitting(true)

    try {
      await register({
        username,
        email: email.trim().toLowerCase(),
        password,
      })

      // Clear sensitive registration state after account creation.
      setPassword('')
      setShowPassword(false)

      // Display the SES verification information dialog.
      setRegistrationSuccessful(true)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setError('This username or email is already registered.')
      } else {
        setError('Unable to create your account. Please try again.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-8">
        <h2 className="text-[28px] font-bold tracking-tight text-[#111827]">
          Create your account
        </h2>
        <p className="mt-2 text-sm text-[#798398]">
          Get started with Issue Tracker.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="register-username"
            className="mb-2 block text-sm font-medium text-[#253047]"
          >
            Username
          </label>
          <input
            id="register-username"
            type="text"
            required
            minLength={3}
            maxLength={30}
            autoComplete="username"
            disabled={isSubmitting || registrationSuccessful}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="Choose a username"
            className="w-full rounded-lg border border-[#dce2ed] px-4 py-3 text-sm text-[#111827] outline-none placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
          />
          <p className="mt-1 text-xs text-[#8994a8]">
            3–30 characters. Letters, numbers, and underscores.
          </p>
        </div>

        <div>
          <label
            htmlFor="register-email"
            className="mb-2 block text-sm font-medium text-[#253047]"
          >
            Email address
          </label>
          <input
            id="register-email"
            type="email"
            required
            autoComplete="email"
            disabled={isSubmitting || registrationSuccessful}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@company.com"
            className="w-full rounded-lg border border-[#dce2ed] px-4 py-3 text-sm text-[#111827] outline-none placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
          />
        </div>

        <div>
          <label
            htmlFor="register-password"
            className="mb-2 block text-sm font-medium text-[#253047]"
          >
            Password
          </label>
          <div className="relative">
            <input
              id="register-password"
              type={showPassword ? 'text' : 'password'}
              required
              minLength={8}
              maxLength={128}
              autoComplete="new-password"
              disabled={isSubmitting || registrationSuccessful}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Create a password"
              className="w-full rounded-lg border border-[#dce2ed] px-4 py-3 pr-14 text-sm text-[#111827] outline-none placeholder:text-[#a3adbd] focus:border-[#6975ee] focus:ring-2 focus:ring-[#6975ee]/15"
            />
            <button
              type="button"
              disabled={isSubmitting || registrationSuccessful}
              onClick={() => setShowPassword((value) => !value)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              className="absolute inset-y-0 right-0 flex w-14 items-center justify-center text-xs font-medium text-[#8994a8] hover:text-[#5965e9]"
            >
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
          <p className="mt-1 text-xs text-[#8994a8]">
            Must be between 8 and 128 characters.
          </p>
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
          disabled={isSubmitting || registrationSuccessful}
          className="w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4b56d4] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting
            ? 'Creating account...'
            : registrationSuccessful
              ? 'Account created'
              : 'Create account'}
        </button>
      </form>

      <p className="mt-7 text-center text-sm text-[#7b8598]">
        Already have an account?{' '}
        <Link
          to="/login"
          className="font-semibold text-[#5965e9] hover:underline"
        >
          Sign in
        </Link>
      </p>

      <dialog
        ref={dialogRef}
        aria-labelledby="registration-success-title"
        aria-describedby="registration-success-description"
        onCancel={(event) => {
          event.preventDefault()
          continueToLogin()
        }}
        className="fixed inset-0 m-auto w-[calc(100%_-_2rem)] max-w-md rounded-2xl border-0 bg-white p-6 shadow-xl backdrop:bg-black/40"
      >
        <div className="text-center">
          <div
            aria-hidden="true"
            className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-green-100 text-2xl text-green-700"
          >
            ✓
          </div>

          <h2
            id="registration-success-title"
            className="text-xl font-bold text-[#111827]"
          >
            Account created successfully!
          </h2>

          <p
            id="registration-success-description"
            className="mt-2 text-sm leading-6 text-[#798398]"
          >
            Your IssueTracker account is ready.
          </p>
        </div>

        <div className="mt-5 rounded-lg border border-[#dce2ed] bg-[#f8f9ff] p-4">
          <p className="text-sm font-semibold text-[#253047]">
            Verify your email for password recovery
          </p>

          <p className="mt-2 text-sm leading-6 text-[#798398]">
            Check your inbox and spam folder for an Amazon Web Services
            verification email. If you receive one, click the verification
            link to enable password recovery.
          </p>
        </div>

        <p className="mt-4 text-center text-sm leading-6 text-[#798398]">
          You can sign in without completing email verification.
        </p>

        <button
          type="button"
          onClick={continueToLogin}
          className="mt-6 w-full rounded-lg bg-[#5965e9] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4b56d4]"
        >
          Continue to sign in
        </button>
      </dialog>
    </AuthLayout>
  )
}

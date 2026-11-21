
import '@testing-library/jest-dom/vitest'

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../api/ApiError'
import { resetPassword } from '../../api/auth_frontend'
import { ResetPasswordPage } from './ResetPasswordPage'

vi.mock('../../api/auth_frontend', () => ({
  resetPassword: vi.fn(),
}))

vi.mock('./AuthLayout', () => ({
  AuthLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}))

const resetPasswordMock = vi.mocked(resetPassword)

const VALID_TOKEN = 'a'.repeat(43)
const NEW_PASSWORD = 'NewSecurePassword456'

function LocationDisplay() {
  const location = useLocation()

  return (
    <div data-testid="current-location">
      {location.pathname}
      {location.search}
    </div>
  )
}

function renderPage(
  path = `/reset-password?token=${VALID_TOKEN}`,
) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ResetPasswordPage />
      <LocationDisplay />
    </MemoryRouter>,
  )
}

function fillPasswords(
  password = NEW_PASSWORD,
  confirmation = NEW_PASSWORD,
) {
  fireEvent.change(
    screen.getByLabelText(/^new password$/i),
    { target: { value: password } },
  )

  fireEvent.change(
    screen.getByLabelText(/^confirm new password$/i),
    { target: { value: confirmation } },
  )
}

function submitForm() {
  fireEvent.click(
    screen.getByRole('button', {
      name: /^reset password$/i,
    }),
  )
}

describe('ResetPasswordPage', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('renders the form when a valid-length token is present', () => {
    renderPage()

    expect(
      screen.getByLabelText(/^new password$/i),
    ).toBeInTheDocument()

    expect(
      screen.getByLabelText(/^confirm new password$/i),
    ).toBeInTheDocument()
  })

  it.each([
    '/reset-password',
    '/reset-password?token=short',
    `/reset-password?token=${'a'.repeat(257)}`,
  ])(
    'rejects a missing or malformed token: %s',
    (path) => {
      renderPage(path)

      expect(
        screen.getByRole('alert'),
      ).toHaveTextContent(/invalid or has expired/i)

      expect(
        screen.queryByLabelText(/^new password$/i),
      ).not.toBeInTheDocument()

      expect(resetPasswordMock).not.toHaveBeenCalled()
    },
  )

  it('rejects mismatched passwords', async () => {
    renderPage()

    fillPasswords(
      NEW_PASSWORD,
      'DifferentPassword123',
    )

    submitForm()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(/passwords do not match/i)

    expect(resetPasswordMock).not.toHaveBeenCalled()
  })

  it.each([
    'short',
    'a'.repeat(129),
  ])(
    'rejects passwords outside the permitted length',
    async (password) => {
      renderPage()

      fillPasswords(password, password)

      const form = screen
        .getByLabelText(/^new password$/i)
        .closest('form')

      expect(form).not.toBeNull()

      fireEvent.submit(form!)

      expect(
        await screen.findByRole('alert'),
      ).toHaveTextContent(
        /password must be between 8 and 128 characters/i,
      )

      expect(resetPasswordMock).not.toHaveBeenCalled()
    },
  )

  it('successfully resets the password and removes the token from the URL', async () => {
    resetPasswordMock.mockResolvedValue({
      message: 'Your password has been reset successfully.',
    })

    renderPage()
    fillPasswords()
    submitForm()

    expect(
      await screen.findByText(/password reset successful/i),
    ).toBeInTheDocument()

    expect(resetPasswordMock).toHaveBeenCalledWith({
      token: VALID_TOKEN,
      new_password: NEW_PASSWORD,
    })

    await waitFor(() => {
      expect(
        screen.getByTestId('current-location'),
      ).toHaveTextContent(/^\/reset-password$/)
    })

    expect(
      screen.queryByLabelText(/^new password$/i),
    ).not.toBeInTheDocument()

    expect(
      screen.getByRole('link', {
        name: /back to sign in/i,
      }),
    ).toHaveAttribute('href', '/login')
  })

  it('handles an expired or invalid token', async () => {
    resetPasswordMock.mockRejectedValue(
      new ApiError(
        400,
        'INVALID_OR_EXPIRED_RESET_TOKEN',
        'The password reset link is invalid or has expired.',
      ),
    )

    renderPage()
    fillPasswords()
    submitForm()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(/invalid or has expired/i)

    expect(
      screen.getByRole('link', {
        name: /request a new reset link/i,
      }),
    ).toHaveAttribute('href', '/forgot-password')

    expect(
      screen.queryByLabelText(/^new password$/i),
    ).not.toBeInTheDocument()
  })

  it('handles backend validation errors', async () => {
    resetPasswordMock.mockRejectedValue(
      new ApiError(
        422,
        'VALIDATION_ERROR',
        'Invalid password',
      ),
    )

    renderPage()
    fillPasswords()
    submitForm()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      /please check your password and try again/i,
    )
  })

  it('does not identify a server failure as an expired token', async () => {
    resetPasswordMock.mockRejectedValue(
      new ApiError(
        503,
        'SERVICE_UNAVAILABLE',
        'Service unavailable',
      ),
    )

    renderPage()
    fillPasswords()
    submitForm()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      /unable to reset your password/i,
    )

    expect(
      screen.getByLabelText(/^new password$/i),
    ).toBeInTheDocument()

    expect(
      screen.queryByText(/invalid or has expired/i),
    ).not.toBeInTheDocument()
  })

  it('prevents duplicate submission while resetting', async () => {
    resetPasswordMock.mockImplementation(
      () => new Promise(() => {}),
    )

    renderPage()
    fillPasswords()
    submitForm()

    await waitFor(() => {
      expect(
        screen.getByRole('button', {
          name: /resetting password/i,
        }),
      ).toBeDisabled()
    })

    expect(resetPasswordMock).toHaveBeenCalledTimes(1)
  })
})

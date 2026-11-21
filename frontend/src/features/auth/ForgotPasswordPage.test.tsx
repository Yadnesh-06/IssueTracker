
import '@testing-library/jest-dom/vitest'

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { forgotPassword } from '../../api/auth_frontend'
import { ForgotPasswordPage } from './ForgotPasswordPage'

vi.mock('../../api/auth_frontend', () => ({
  forgotPassword: vi.fn(),
}))

vi.mock('./AuthLayout', () => ({
  AuthLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}))

const forgotPasswordMock = vi.mocked(forgotPassword)

function renderPage() {
  return render(
    <MemoryRouter>
      <ForgotPasswordPage />
    </MemoryRouter>,
  )
}

function submitEmail(email: string) {
  fireEvent.change(
    screen.getByLabelText(/email/i),
    { target: { value: email } },
  )

  fireEvent.click(
    screen.getByRole('button', { name: /continue/i }),
  )
}

describe('ForgotPasswordPage', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('renders the password recovery form', () => {
    renderPage()

    expect(screen.getByLabelText(/email/i)).toBeInTheDocument()

    expect(
      screen.getByRole('button', { name: /continue/i }),
    ).toBeInTheDocument()
  })

  it('submits the email address to the recovery API', async () => {
    forgotPasswordMock.mockResolvedValue({
      message: 'Password reset instructions will be sent.',
    })

    renderPage()
    submitEmail('user@example.com')

    await waitFor(() => {
      expect(forgotPasswordMock).toHaveBeenCalledTimes(1)

      expect(forgotPasswordMock).toHaveBeenCalledWith({
        email: 'user@example.com',
      })
    })
  })

  it.each([
    'registered@example.com',
    'unregistered@example.com',
  ])(
    'displays the same generic response for %s',
    async (email) => {
      forgotPasswordMock.mockResolvedValue({
        message: 'Password reset instructions will be sent.',
      })

      renderPage()
      submitEmail(email)

      expect(
        await screen.findByText(
          /if an eligible account exists/i,
        ),
      ).toBeInTheDocument()
    },
  )

  it('displays an error when the recovery request fails', async () => {
    forgotPasswordMock.mockRejectedValue(
      new Error('Network unavailable'),
    )

    renderPage()
    submitEmail('user@example.com')

    expect(
      await screen.findByRole('alert'),
    ).toBeInTheDocument()
  })

  it('disables submission while a request is pending', async () => {
    forgotPasswordMock.mockImplementation(
      () => new Promise(() => {}),
    )

    renderPage()
    submitEmail('user@example.com')

    await waitFor(() => {
      expect(
        screen.getByRole('button', {
          name: /submitting/i,
        }),
      ).toBeDisabled()
    })

    expect(forgotPasswordMock).toHaveBeenCalledTimes(1)
  })
})

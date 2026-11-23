
import '@testing-library/jest-dom/vitest'

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { ApiError } from '../../api/ApiError'
import { register, resendEmailVerification } from '../../api/auth_frontend'
import { RegisterPage } from './RegisterPage'

vi.mock('../../api/auth_frontend', () => ({
  register: vi.fn(),
  resendEmailVerification: vi.fn(),
}))

vi.mock('./AuthLayout', () => ({
  AuthLayout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}))

const registerMock = vi.mocked(register)
const resendVerificationMock = vi.mocked(resendEmailVerification)

const originalShowModal = Object.getOwnPropertyDescriptor(
  HTMLDialogElement.prototype,
  'showModal',
)

const originalClose = Object.getOwnPropertyDescriptor(
  HTMLDialogElement.prototype,
  'close',
)

function LoginDestination() {
  const location = useLocation()

  return (
    <div>
      <h1>Login page</h1>

      {location.state?.registered && (
        <p>Registration successful</p>
      )}
    </div>
  )
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/register']}>
      <Routes>
        <Route
          path="/register"
          element={<RegisterPage />}
        />

        <Route
          path="/login"
          element={<LoginDestination />}
        />
      </Routes>
    </MemoryRouter>,
  )
}

function fillRegistrationForm() {
  fireEvent.change(
    screen.getByLabelText(/^username$/i),
    { target: { value: 'test_user' } },
  )

  fireEvent.change(
    screen.getByLabelText(/^email address$/i),
    { target: { value: 'user@example.com' } },
  )

  fireEvent.change(
    screen.getByLabelText(/^password$/i),
    { target: { value: 'SecurePassword123' } },
  )
}

function submitRegistration() {
  fireEvent.click(
    screen.getByRole('button', {
      name: /^create account$/i,
    }),
  )
}

function mockSuccessfulRegistration() {
  registerMock.mockResolvedValue({
    id: '123e4567-e89b-12d3-a456-426614174000',
    username: 'test_user',
    email: 'user@example.com',
    display_name: null,
    status: 'active',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    email_verification_status: 'PENDING',
  } as Awaited<ReturnType<typeof register>>)
}

describe('RegisterPage', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    resendVerificationMock.mockResolvedValue({
      message: 'If an unverified account exists, a verification email has been requested.',
    })

    // jsdom may not implement native HTML dialog methods.
    // Define test-only implementations instead of using vi.spyOn().
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'showModal',
      {
        configurable: true,
        writable: true,
        value: vi.fn(function (this: HTMLDialogElement) {
          this.setAttribute('open', '')
        }),
      },
    )

    Object.defineProperty(
      HTMLDialogElement.prototype,
      'close',
      {
        configurable: true,
        writable: true,
        value: vi.fn(function (this: HTMLDialogElement) {
          this.removeAttribute('open')
        }),
      },
    )
  })

  afterEach(() => {
    cleanup()

    // Restore the original dialog methods if they existed.
    if (originalShowModal) {
      Object.defineProperty(
        HTMLDialogElement.prototype,
        'showModal',
        originalShowModal,
      )
    } else {
      Reflect.deleteProperty(
        HTMLDialogElement.prototype,
        'showModal',
      )
    }

    if (originalClose) {
      Object.defineProperty(
        HTMLDialogElement.prototype,
        'close',
        originalClose,
      )
    } else {
      Reflect.deleteProperty(
        HTMLDialogElement.prototype,
        'close',
      )
    }

    vi.restoreAllMocks()
  })

  it('renders the existing registration form', () => {
    renderPage()

    expect(
      screen.getByLabelText(/^username$/i),
    ).toBeInTheDocument()

    expect(
      screen.getByLabelText(/^email address$/i),
    ).toBeInTheDocument()

    expect(
      screen.getByLabelText(/^password$/i),
    ).toBeInTheDocument()
  })

  it('opens the verification dialog after successful registration', async () => {
    mockSuccessfulRegistration()

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    const dialog = await screen.findByRole('dialog')

    expect(dialog).toHaveAttribute('open')

    expect(
      within(dialog).getByText(
        /account created successfully/i,
      ),
    ).toBeInTheDocument()

    expect(registerMock).toHaveBeenCalledWith({
      username: 'test_user',
      email: 'user@example.com',
      password: 'SecurePassword123',
    })

    expect(
      screen.queryByRole('heading', {
        name: /login page/i,
      }),
    ).not.toBeInTheDocument()
  })

  it('explains SES verification without blocking login', async () => {
    mockSuccessfulRegistration()

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    const dialog = await screen.findByRole('dialog')

    expect(
      within(dialog).getByText(
        /verify your email for password recovery/i,
      ),
    ).toBeInTheDocument()

    expect(
      within(dialog).getByText(
        /aws accepted the verification request/i,
      ),
    ).toBeInTheDocument()

    expect(
      within(dialog).getByText(
        /you can sign in without completing email verification/i,
      ),
    ).toBeInTheDocument()
  })

  it('tells the user when AWS rejected the verification request', async () => {
    registerMock.mockResolvedValue({
      id: '123e4567-e89b-12d3-a456-426614174000',
      username: 'test_user',
      email: 'user@example.com',
      display_name: null,
      status: 'active',
      created_at: '2026-01-01T00:00:00Z',
      email_verification_status: 'UNAVAILABLE',
    })

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    expect(await screen.findByText(/aws did not accept the verification request/i)).toBeInTheDocument()
  })

  it('allows the user to request another verification email', async () => {
    mockSuccessfulRegistration()
    renderPage()
    fillRegistrationForm()
    submitRegistration()

    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: /resend verification email/i }))

    await waitFor(() => expect(resendVerificationMock).toHaveBeenCalledWith('user@example.com'))
    expect(await within(dialog).findByRole('status')).toHaveTextContent(/verification email has been requested/i)
  })

  it('navigates to login when the user continues', async () => {
    mockSuccessfulRegistration()

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    const dialog = await screen.findByRole('dialog')

    fireEvent.click(
      within(dialog).getByRole('button', {
        name: /continue to sign in/i,
      }),
    )

    expect(
      await screen.findByRole('heading', {
        name: /login page/i,
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByText(/registration successful/i),
    ).toBeInTheDocument()
  })

  it('clears the password and disables registration after success', async () => {
    mockSuccessfulRegistration()

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    await screen.findByRole('dialog')

    expect(
      screen.getByLabelText(/^password$/i),
    ).toHaveValue('')

    expect(
      screen.getByRole('button', {
        name: /^account created$/i,
      }),
    ).toBeDisabled()

    expect(registerMock).toHaveBeenCalledTimes(1)
  })

  it('does not open the dialog when registration fails', async () => {
    registerMock.mockRejectedValue(
      new ApiError(
        409,
        'USER_ALREADY_EXISTS',
        'User already exists',
      ),
    )

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      /this username or email is already registered/i,
    )

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()
  })

  it('handles registration server failures', async () => {
    registerMock.mockRejectedValue(
      new ApiError(
        500,
        'INTERNAL_ERROR',
        'Internal server error',
      ),
    )

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      /unable to create your account/i,
    )

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()
  })

  it('prevents duplicate registration while submitting', async () => {
    registerMock.mockImplementation(
      () => new Promise(() => {}),
    )

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    await waitFor(() => {
      expect(
        screen.getByRole('button', {
          name: /creating account/i,
        }),
      ).toBeDisabled()
    })

    fireEvent.click(
      screen.getByRole('button', {
        name: /creating account/i,
      }),
    )

    expect(registerMock).toHaveBeenCalledTimes(1)
  })

  it('allows the user to dismiss the dialog and continue to login', async () => {
    mockSuccessfulRegistration()

    renderPage()
    fillRegistrationForm()
    submitRegistration()

    const dialog = await screen.findByRole('dialog')

    fireEvent(
      dialog,
      new Event('cancel', {
        bubbles: true,
        cancelable: true,
      }),
    )

    expect(
      await screen.findByRole('heading', {
        name: /login page/i,
      }),
    ).toBeInTheDocument()
  })
})

import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { getCurrentUser, type User } from '../../api/auth_frontend'
import {
  deleteProfilePicture,
  updateUserProfile,
  uploadProfilePicture,
  type UserProfile,
} from '../../api/users'
import { ProfilePage } from './ProfilePage'

const auth = vi.hoisted(() => ({
  user: null as User | null,
  updateUser: vi.fn(),
}))

vi.mock('../../api/auth_frontend', () => ({ getCurrentUser: vi.fn() }))
vi.mock('../../auth/useAuth', () => ({ useAuth: () => auth }))
vi.mock('../../api/users', () => ({
  deleteProfilePicture: vi.fn(),
  updateUserProfile: vi.fn(),
  uploadProfilePicture: vi.fn(),
}))

const profile: UserProfile = {
  id: 'user-id',
  username: 'developer',
  email: 'developer@example.com',
  display_name: 'Dev User',
  status: 'active',
  created_at: '2026-01-01T00:00:00Z',
  bio: null,
  job_title: null,
  profile_picture_url: null,
}

beforeEach(() => {
  vi.clearAllMocks()
  auth.user = { ...profile }
})

afterEach(cleanup)

it('opens the image chooser from the camera button', () => {
  const inputClick = vi.spyOn(HTMLInputElement.prototype, 'click')
  render(<ProfilePage />)

  fireEvent.click(screen.getByRole('button', { name: 'Choose profile picture' }))

  expect(inputClick).toHaveBeenCalledOnce()
  inputClick.mockRestore()
})

it('saves editable profile fields and updates the signed-in user', async () => {
  vi.mocked(updateUserProfile).mockResolvedValue({ ...profile, display_name: 'Dev Updated' })
  render(<ProfilePage />)

  fireEvent.change(screen.getByRole('textbox', { name: /display name optional/i }), {
    target: { value: 'Dev Updated' },
  })
  fireEvent.change(screen.getByRole('textbox', { name: /job title optional/i }), {
    target: { value: 'Engineer' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

  await waitFor(() => expect(updateUserProfile).toHaveBeenCalledWith({
    display_name: 'Dev Updated',
    job_title: 'Engineer',
    bio: null,
  }))
  expect(auth.updateUser).toHaveBeenCalledWith(expect.objectContaining({ display_name: 'Dev Updated' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Your profile changes have been saved.')
})

it('allows clearing the optional display name', async () => {
  vi.mocked(updateUserProfile).mockResolvedValue({ ...profile, display_name: null })
  render(<ProfilePage />)

  fireEvent.change(screen.getByRole('textbox', { name: /display name/i }), {
    target: { value: '' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

  await waitFor(() => expect(updateUserProfile).toHaveBeenCalledWith({
    display_name: null,
    job_title: null,
    bio: null,
  }))
  expect(await screen.findByRole('status')).toHaveTextContent('Your profile changes have been saved.')
})

it('previews a selected picture locally and only uploads it after saving', async () => {
  vi.mocked(uploadProfilePicture).mockResolvedValue({
    ...profile,
    profile_picture_url: 'https://images.example/avatar.png',
  })
  vi.mocked(updateUserProfile).mockResolvedValue({
    ...profile,
    profile_picture_url: 'https://images.example/avatar.png',
  })
  render(<ProfilePage />)
  const image = new File(['image-bytes'], 'avatar.png', { type: 'image/png' })

  fireEvent.change(screen.getByLabelText('Choose a profile picture'), {
    target: { files: [image] },
  })
  expect(screen.getByAltText('Profile preview').getAttribute('src')).toMatch(/^blob:/)
  expect(uploadProfilePicture).not.toHaveBeenCalled()
  expect(auth.updateUser).not.toHaveBeenCalled()

  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

  await waitFor(() => expect(uploadProfilePicture).toHaveBeenCalledWith(image))
  expect(updateUserProfile).toHaveBeenCalledOnce()
  expect(auth.updateUser).toHaveBeenCalledWith(expect.objectContaining({
    profile_picture_url: 'https://images.example/avatar.png',
  }))
})

it('waits until save to remove an existing profile picture', async () => {
  auth.user = { ...profile, profile_picture_url: 'https://images.example/avatar.png' }
  vi.mocked(deleteProfilePicture).mockResolvedValue(profile)
  vi.mocked(updateUserProfile).mockResolvedValue(profile)
  render(<ProfilePage />)

  fireEvent.click(screen.getByRole('button', { name: 'Remove photo' }))
  expect(deleteProfilePicture).not.toHaveBeenCalled()
  expect(auth.updateUser).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

  await waitFor(() => expect(deleteProfilePicture).toHaveBeenCalledOnce())
  expect(auth.updateUser).toHaveBeenCalledWith(profile)
})

it('refreshes a profile picture URL when the current image cannot load', async () => {
  auth.user = { ...profile, profile_picture_url: 'https://images.example/expired.png' }
  vi.mocked(getCurrentUser).mockResolvedValue({
    ...profile,
    profile_picture_url: 'https://images.example/refreshed.png',
  })
  render(<ProfilePage />)

  fireEvent.error(screen.getByAltText('Profile preview'))

  await waitFor(() => expect(getCurrentUser).toHaveBeenCalledOnce())
  expect(auth.updateUser).toHaveBeenCalledWith(expect.objectContaining({
    profile_picture_url: 'https://images.example/refreshed.png',
  }))
})

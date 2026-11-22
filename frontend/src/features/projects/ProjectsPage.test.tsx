import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/ApiError'
import { createProject, listProjects } from '../../api/projects'
import { ProjectsPage } from './ProjectsPage'

vi.mock('../../api/projects', () => ({ createProject: vi.fn(), listProjects: vi.fn() }))
const auth = vi.hoisted(() => ({ user: { username: 'developer', display_name: 'Dev User' } }))
vi.mock('../../auth/useAuth', () => ({ useAuth: () => auth }))

const project = {
  id: 'project-id', key: 'TEAM', name: 'Team', issue_counter: 0,
  created_by: null, created_at: '2026-01-01T00:00:00Z',
}

function renderProjects() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><ProjectsPage /></MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  vi.resetAllMocks()
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = true },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value(this: HTMLDialogElement) { this.open = false },
  })
})

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
})

it('links projects to their issues and handles validation, duplicates, and successful creation', async () => {
  vi.mocked(listProjects).mockResolvedValueOnce([project]).mockResolvedValue([
    project, { ...project, id: 'new-id', key: 'WORK', name: 'Work' },
  ])
  vi.mocked(createProject)
    .mockRejectedValueOnce(new ApiError(409, 'PROJECT_KEY_TAKEN', 'Key is already taken.'))
    .mockResolvedValue({ ...project, id: 'new-id', key: 'WORK', name: 'Work' })
  renderProjects()

  expect(screen.getByRole('status')).toHaveTextContent('Loading projects')
  expect(await screen.findByRole('link', { name: 'Team' })).toHaveAttribute('href', '/issues?project=project-id')
  fireEvent.click(screen.getByRole('button', { name: 'Create project' }))
  const dialog = within(screen.getByRole('dialog'))
  const submit = dialog.getByRole('button', { name: 'Create project' })
  fireEvent.click(submit)
  expect(dialog.getByRole('alert')).toHaveTextContent('uppercase English letters')
  expect(createProject).not.toHaveBeenCalled()

  fireEvent.change(dialog.getByRole('textbox', { name: 'Project name' }), { target: { value: 'Work' } })
  fireEvent.change(dialog.getByRole('textbox', { name: 'Project key' }), { target: { value: 'WORK' } })
  fireEvent.click(submit)
  expect(await dialog.findByRole('alert')).toHaveTextContent('Key is already taken.')
  fireEvent.click(submit)
  expect(await screen.findByRole('link', { name: 'Work' })).toHaveAttribute('href', '/issues?project=new-id')
  expect(createProject).toHaveBeenLastCalledWith({ key: 'WORK', name: 'Work' }, expect.anything())
})

it('shows a loading failure and can retry to an empty result', async () => {
  vi.mocked(listProjects).mockRejectedValueOnce(new Error('network')).mockResolvedValue([])
  renderProjects()
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load projects.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('No projects found.')).toBeInTheDocument()
})

it('welcomes the signed-in user by display name and falls back to username', async () => {
  vi.mocked(listProjects).mockResolvedValue([])
  renderProjects()
  expect(await screen.findByRole('heading', { name: 'Welcome, Dev User' })).toBeInTheDocument()

  cleanup()
  auth.user.display_name = '  '
  auth.user.username = 'developer_1'
  renderProjects()
  expect(await screen.findByRole('heading', { name: 'Welcome, developer_1' })).toBeInTheDocument()
})


it('focuses the project name and restores focus when the dialog is dismissed', async () => {
  vi.mocked(listProjects).mockResolvedValue([project])
  renderProjects()
  const trigger = screen.getByRole('button', { name: 'Create project' })
  fireEvent.click(trigger)
  const dialog = within(screen.getByRole('dialog'))
  expect(dialog.getByRole('textbox', { name: 'Project name' })).toHaveFocus()
  fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(trigger).toHaveFocus()
})

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { ApiError } from '../../api/ApiError'
import { addProjectMember, getProjectMembers, getProjects, removeProjectMember, type ProjectMember } from '../../api/projects'
import { getUsersByIds, searchUsers, type UserSearchResult } from '../../api/users'
import type { AuthContextValue } from '../../auth/authContextValue'
import { useAuth } from '../../auth/useAuth'
import { deferred } from '../../test/deferred'
import { MembersPage } from './MembersPage'

vi.mock('../../api/projects', () => ({
  getProjectMembers: vi.fn(), getProjects: vi.fn(), addProjectMember: vi.fn(), removeProjectMember: vi.fn(),
}))
vi.mock('../../api/users', () => ({ getUsersByIds: vi.fn(), searchUsers: vi.fn() }))
vi.mock('../../auth/useAuth', () => ({ useAuth: vi.fn() }))
vi.mock('../../components/NotificationBell', () => ({ NotificationBell: () => null }))

const project = { id: 'project', key: 'TEAM', name: 'Project', issue_counter: 0, created_by: 'admin', created_at: '' }
const ada = { id: 'admin', username: 'ada', display_name: 'Ada' }
const alan = { id: 'member', username: 'alan', display_name: 'Alan' }
const alice = { id: 'new', username: 'alice', display_name: 'Alice' }
const alex = { id: 'other', username: 'alex', display_name: 'Alex' }

function membership(userId: string, role: ProjectMember['role'] = 'member'): ProjectMember {
  return { id: userId, user_id: userId, project_id: project.id, role, added_at: '' }
}

function renderMembers(userId = ada.id) {
  const value = { user: {
    id: userId, username: userId, email: null, display_name: null, status: 'active', created_at: '',
  }, isLoading: false, isAuthenticated: true, login: vi.fn(), logout: vi.fn(), updateUser: vi.fn<AuthContextValue['updateUser']>() }
  vi.mocked(useAuth).mockReturnValue(value)
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/projects/project/members']}>
        <Routes><Route path="/projects/:projectId/members" element={<MembersPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

async function openDialog() {
  fireEvent.click(await screen.findByRole('button', { name: 'Add member' }))
  return within(screen.getByRole('dialog', { name: 'Add members' }))
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(getProjects).mockResolvedValue([project])
  vi.mocked(getProjectMembers).mockResolvedValue([membership(ada.id, 'admin'), membership(alan.id)])
  vi.mocked(getUsersByIds).mockResolvedValue([ada, alan, alice, alex].map((user) => ({ ...user, status: 'active' })))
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
  vi.restoreAllMocks()
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
})

it('debounces live search, disables existing members, and reports partial adds', async () => {
  const search = deferred<UserSearchResult[]>()
  vi.mocked(searchUsers).mockReturnValue(search.promise)
  vi.mocked(addProjectMember).mockResolvedValueOnce(membership(alice.id))
    .mockRejectedValueOnce(new ApiError(422, 'INVALID_MEMBER', 'User is inactive'))
  renderMembers()
  const dialog = await openDialog()
  const input = dialog.getByRole('searchbox', { name: 'Search users' })
  fireEvent.change(input, { target: { value: 'a' } })
  expect(searchUsers).not.toHaveBeenCalled()
  fireEvent.change(input, { target: { value: 'al' } })
  expect(await dialog.findByText('Searching users…')).toBeInTheDocument()
  expect(searchUsers).toHaveBeenCalledWith('al', expect.any(AbortSignal))
  search.resolve([alan, alice, alex])
  expect(await dialog.findByRole('checkbox', { name: /Already a member/ })).toBeDisabled()
  fireEvent.click(dialog.getByRole('checkbox', { name: /Alice/ }))
  fireEvent.click(dialog.getByRole('checkbox', { name: /Alex/ }))
  const submit = dialog.getByRole('button', { name: 'Add members' })
  fireEvent.click(submit)
  fireEvent.click(submit)
  expect(await dialog.findByRole('alert')).toHaveTextContent('Added 1. Failed to add 1.')
  expect(dialog.getByRole('alert')).toHaveTextContent('User is inactive')
  expect(addProjectMember).toHaveBeenCalledTimes(2)
  expect(addProjectMember).toHaveBeenNthCalledWith(1, project.id, alice.id)
  expect(addProjectMember).toHaveBeenNthCalledWith(2, project.id, alex.id)
  expect(within(dialog.getByRole('list', { name: 'Selected users' })).getAllByRole('listitem')).toHaveLength(1)
})

it('shows search errors and ignores older results after the query changes', async () => {
  const oldSearch = deferred<UserSearchResult[]>()
  vi.mocked(searchUsers).mockReturnValueOnce(oldSearch.promise)
    .mockRejectedValueOnce(new ApiError(503, 'UNAVAILABLE', 'Search is unavailable'))
  renderMembers()
  const dialog = await openDialog()
  const input = dialog.getByRole('searchbox')
  fireEvent.change(input, { target: { value: 'ali' } })
  expect(await dialog.findByText('Searching users…')).toBeInTheDocument()
  fireEvent.change(input, { target: { value: 'ale' } })
  expect(await dialog.findByRole('alert')).toHaveTextContent('Search is unavailable')
  oldSearch.resolve([alice])
  expect(dialog.queryByRole('checkbox', { name: /Alice/ })).toBeNull()
})

it('shows a roster without management controls for ordinary members', async () => {
  renderMembers(alan.id)
  expect(await screen.findByText('Ada (@ada)')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add member' })).toBeNull()
  expect(screen.queryByRole('button', { name: /Remove/ })).toBeNull()
})

it('confirms removal and refreshes the list', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValue(true)
  vi.mocked(removeProjectMember).mockImplementation(async () => {
    vi.mocked(getProjectMembers).mockResolvedValue([membership(ada.id, 'admin')])
  })
  renderMembers()
  const remove = await screen.findByRole('button', { name: 'Remove Alan (@alan)' })
  fireEvent.click(remove)
  expect(removeProjectMember).not.toHaveBeenCalled()
  fireEvent.click(remove)
  expect(confirm).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('Member removed.')).toBeInTheDocument()
  expect(removeProjectMember).toHaveBeenCalledWith(project.id, alan.id)
  await waitFor(() => expect(screen.queryByText('Alan (@alan)')).toBeNull())
})

it('hides management and roster when the API revokes access', async () => {
  vi.mocked(getProjectMembers).mockRejectedValue(new ApiError(404, 'PROJECT_NOT_FOUND', 'Project not found'))
  renderMembers()
  expect(await screen.findByRole('alert')).toHaveTextContent('Project not found')
  expect(screen.queryByRole('list', { name: 'Project members' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Add member' })).toBeNull()
})

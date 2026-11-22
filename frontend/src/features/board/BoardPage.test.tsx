import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getProjectIssues, rankIssue, updateIssueStatus } from '../../api/issues'
import { completeSprint, getProjectSprints, startSprint } from '../../api/sprints'
import { getProjects } from '../../api/projects'
import { getUsersByIds } from '../../api/users'
import { BacklogPage } from '../backlog/BacklogPage'
import { BoardPage } from './BoardPage'

vi.mock('../../api/issues', () => ({
  getProjectIssues: vi.fn(),
  rankIssue: vi.fn(),
  updateIssueStatus: vi.fn(),
}))
vi.mock('../../api/sprints', () => ({
  getProjectSprints: vi.fn(), startSprint: vi.fn(), completeSprint: vi.fn(),
}))
vi.mock('../../api/projects', () => ({ getProjects: vi.fn() }))
vi.mock('../../api/users', () => ({ getUsersByIds: vi.fn() }))

const project = {
  id: 'project-1',
  key: 'TEAM',
  name: 'Team project',
  issue_counter: 3,
  created_by: 'user-1',
  created_at: '2026-11-20T00:00:00Z',
}

const activeSprint = {
  id: 'sprint-1',
  project_id: project.id,
  name: 'November iteration',
  goal: 'Ship the board',
  state: 'active' as const,
  start_date: '2026-11-01',
  end_date: '2026-11-14',
  created_at: '2026-10-28T00:00:00Z',
}

const todoIssue = {
  id: 'issue-1',
  key: 'TEAM-1',
  type: 'story' as const,
  title: 'Review the sprint plan',
  status: 'todo' as const,
  priority: 'medium' as const,
  assignee_id: 'user-2',
  reporter_id: 'user-1',
  parent_id: null,
  parent_key: null,
  sprint_id: activeSprint.id,
  labels: [],
  story_points: 3,
  due_date: null,
  rank: 'a0',
  updated_at: '2026-11-20T00:00:00Z',
}

const subtask = {
  ...todoIssue,
  id: 'issue-2',
  key: 'TEAM-2',
  type: 'task' as const,
  title: 'Collect review notes',
  status: 'in_progress' as const,
  assignee_id: null,
  parent_id: todoIssue.id,
  parent_key: todoIssue.key,
  rank: 'a1',
}

const todoSibling = {
  ...todoIssue,
  id: 'issue-3',
  key: 'TEAM-3',
  title: 'Write follow-up notes',
  rank: 'a2',
}

function renderPage(path: 'board' | 'backlog') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/projects/${project.id}/${path}`]}>
        <Routes>
          <Route path="/projects/:projectId/board" element={<BoardPage />} />
          <Route path="/projects/:projectId/backlog" element={<BacklogPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('project board and backlog', () => {
  afterEach(() => cleanup())

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getProjects).mockResolvedValue([project])
    vi.mocked(getProjectSprints).mockResolvedValue({ items: [activeSprint] })
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'none') return []
      if (sprint === activeSprint.id || sprint === 'active') return [todoIssue, todoSibling, subtask]
      return [todoIssue, todoSibling, subtask]
    })
    vi.mocked(rankIssue).mockImplementation(async (issueId) => ({ id: issueId, rank: 'a1' }))
    vi.mocked(updateIssueStatus).mockImplementation(async (issueId, status) => ({ id: issueId, status }))
    vi.mocked(getUsersByIds).mockResolvedValue([
      { id: 'user-2', username: 'alex', display_name: 'Alex Rivera', status: 'active' },
    ])
  })

  it('shows all status columns and subtask parent keys on board cards', async () => {
    renderPage('board')

    expect(await screen.findByRole('heading', { name: 'To Do' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'In Progress' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'In Review' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Done' })).toBeInTheDocument()
    expect(await screen.findByText('Subtask of')).toBeInTheDocument()
    expect(screen.getByText('TEAM-1', { selector: 'strong' })).toBeInTheDocument()
  })

  it('starts a planned sprint and completes it using server-confirmed state', async () => {
    const planned = { ...activeSprint, state: 'planned' as const }
    const completed = { ...activeSprint, state: 'completed' as const }
    vi.mocked(getProjectSprints).mockResolvedValue({ items: [planned] })
    vi.mocked(startSprint).mockImplementationOnce(async () => {
      vi.mocked(getProjectSprints).mockResolvedValue({ items: [activeSprint] })
      return activeSprint
    })
    vi.mocked(completeSprint).mockImplementationOnce(async () => {
      vi.mocked(getProjectSprints).mockResolvedValue({ items: [completed] })
      vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => sprint ? [] : [todoIssue])
      return { sprint: completed, moved_issue_ids: [todoIssue.id] }
    })
    renderPage('board')
    await screen.findByRole('option', { name: /November iteration.*planned/ })
    fireEvent.change(screen.getByLabelText('Sprint'), { target: { value: planned.id } })
    fireEvent.click(screen.getByRole('button', { name: 'Start Sprint' }))
    const complete = await screen.findByRole('button', { name: 'Complete Sprint' })
    await waitFor(() => expect(complete).toBeEnabled())
    expect(startSprint).toHaveBeenCalledWith(planned.id)
    fireEvent.click(complete)
    expect(await screen.findByRole('option', { name: /November iteration.*completed/ })).toBeInTheDocument()
    expect(await screen.findByText('No issues in this view yet.')).toBeInTheDocument()
    expect(completeSprint).toHaveBeenCalledWith(activeSprint.id)
  })

  it.each(['start', 'complete'] as const)('shows a rejected sprint %s and retains the current state', async (action) => {
    const sprint = { ...activeSprint, state: action === 'start' ? 'planned' as const : 'active' as const }
    vi.mocked(getProjectSprints).mockResolvedValue({ items: [sprint] })
    vi.mocked(action === 'start' ? startSprint : completeSprint).mockRejectedValueOnce(new Error('Transition rejected'))
    renderPage('board')
    await screen.findByRole('option', { name: /November iteration/ })
    if (action === 'start') fireEvent.change(screen.getByLabelText('Sprint'), { target: { value: sprint.id } })
    const button = screen.getByRole('button', { name: action === 'start' ? 'Start Sprint' : 'Complete Sprint' })
    fireEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent('Transition rejected')
    expect(button).toBeEnabled()
  })

  it('groups issue cards into assignee swimlanes when requested', async () => {
    renderPage('board')
    await screen.findByRole('heading', { name: 'Review the sprint plan' })

    fireEvent.change(screen.getByLabelText('Group by'), {
      target: { value: 'assignee' },
    })

    expect(await screen.findByRole('heading', { name: 'Alex Rivera' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Unassigned' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Alex Rivera, To Do' })).toBeInTheDocument()
  })

  it('reorders board issues through adjacent rank neighbors', async () => {
    renderPage('board')
    await screen.findByRole('heading', { name: 'Review the sprint plan' })

    fireEvent.click(screen.getByRole('button', { name: 'Move TEAM-1 down' }))

    await waitFor(() => {
      expect(rankIssue).toHaveBeenCalledWith(
        todoIssue.id,
        { after_id: todoSibling.id, before_id: null },
      )
    })
  })

  it('patches status before rank when a card is dropped into another column', async () => {
    renderPage('board')
    const cardTitle = await screen.findByRole('heading', { name: 'Review the sprint plan' })
    const dataTransfer = { setData: vi.fn(), effectAllowed: '' }

    fireEvent.dragStart(cardTitle.closest('article')!, { dataTransfer })
    const inProgressColumn = screen.getByRole('region', { name: 'In Progress' })
    fireEvent.dragOver(inProgressColumn, { dataTransfer })
    fireEvent.drop(inProgressColumn, { dataTransfer })

    await waitFor(() => expect(rankIssue).toHaveBeenCalled())
    expect(updateIssueStatus).toHaveBeenNthCalledWith(1, todoIssue.id, 'in_progress')
    expect(rankIssue).toHaveBeenCalledWith(todoIssue.id, {
      after_id: subtask.id,
      before_id: todoSibling.id,
    })
    expect(vi.mocked(updateIssueStatus).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(rankIssue).mock.invocationCallOrder[0],
    )
  })

  it('compensates status and restores the board when the rank request fails', async () => {
    vi.mocked(rankIssue).mockRejectedValueOnce(new Error('rank request failed'))
    renderPage('board')
    const cardTitle = await screen.findByRole('heading', { name: 'Review the sprint plan' })
    const dataTransfer = { setData: vi.fn(), effectAllowed: '' }

    fireEvent.dragStart(cardTitle.closest('article')!, { dataTransfer })
    const inProgressColumn = screen.getByRole('region', { name: 'In Progress' })
    fireEvent.drop(inProgressColumn, { dataTransfer })

    await waitFor(() => expect(updateIssueStatus).toHaveBeenCalledTimes(2))
    expect(updateIssueStatus).toHaveBeenNthCalledWith(2, todoIssue.id, 'todo')
    expect(
      within(screen.getByRole('region', { name: 'To Do' })).getByText('Review the sprint plan'),
    ).toBeInTheDocument()
    expect(
      within(inProgressColumn).queryByText('Review the sprint plan'),
    ).not.toBeInTheDocument()
  })

  it('restores the board and skips rank when the status request fails', async () => {
    vi.mocked(updateIssueStatus).mockRejectedValueOnce(new Error('status request failed'))
    renderPage('board')
    const cardTitle = await screen.findByRole('heading', { name: 'Review the sprint plan' })
    const dataTransfer = { setData: vi.fn(), effectAllowed: '' }

    fireEvent.dragStart(cardTitle.closest('article')!, { dataTransfer })
    const inProgressColumn = screen.getByRole('region', { name: 'In Progress' })
    fireEvent.drop(inProgressColumn, { dataTransfer })

    await screen.findByRole('alert')
    expect(rankIssue).not.toHaveBeenCalled()
    expect(updateIssueStatus).toHaveBeenCalledTimes(1)
    expect(
      within(screen.getByRole('region', { name: 'To Do' })).getByText('Review the sprint plan'),
    ).toBeInTheDocument()
    expect(
      within(inProgressColumn).queryByText('Review the sprint plan'),
    ).not.toBeInTheDocument()
  })

  it('shows backlog issues and sprint sections from the selected project', async () => {
    const backlogIssue = { ...todoIssue, id: 'issue-3', key: 'TEAM-3', title: 'Unscheduled work', sprint_id: null }
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'none') return [backlogIssue]
      return [todoIssue, subtask]
    })

    renderPage('backlog')

    expect(await screen.findByText('Unscheduled work')).toBeInTheDocument()
    const sprintSummary = await screen.findByText('November iteration')
    expect(sprintSummary).toBeInTheDocument()
    expect(within(sprintSummary.closest('summary')!).getByText('active')).toBeInTheDocument()
    expect(await screen.findByText('Review the sprint plan')).toBeInTheDocument()
  })
})

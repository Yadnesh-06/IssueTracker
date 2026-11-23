import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getProjectIssues, rankIssue, updateIssue, updateIssueStatus } from '../../api/issues'
import { completeSprint, createSprint, getProjectSprints, startSprint } from '../../api/sprints'
import { getProjects } from '../../api/projects'
import { getUsersByIds } from '../../api/users'
import { issueFixture } from '../issues/issueFixture'
import { BacklogPage } from '../backlog/BacklogPage'
import { BoardPage } from './BoardPage'

vi.mock('../../api/issues', () => ({
  getProjectIssues: vi.fn(),
  rankIssue: vi.fn(),
  updateIssue: vi.fn(),
  updateIssueStatus: vi.fn(),
}))
vi.mock('../../api/sprints', () => ({
  getProjectSprints: vi.fn(), createSprint: vi.fn(), startSprint: vi.fn(), completeSprint: vi.fn(),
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

async function dragTo(target: HTMLElement, key = 'TEAM-1', y = 55) {
  const handle = screen.getByRole('button', { name: `Move ${key}` })
  const moving = handle.closest('article')!.parentElement!
  const rect = (x: number, y: number, width: number, height: number) =>
    new DOMRect(x, y, width, height)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    if (this === handle || this === moving || this === moving.parentElement) return rect(10, 20, 90, 60)
    if (this === target) return rect(200, 20, 120, 150)
    return rect(0, 0, 0, 0)
  })

  fireEvent.pointerDown(handle, { isPrimary: true, button: 0, clientX: 35, clientY: 45 })
  fireEvent.pointerMove(handle, { isPrimary: true, clientX: 50, clientY: 45 })
  await waitFor(() => expect(handle).toHaveAttribute('aria-pressed', 'true'))
  fireEvent.pointerMove(handle, { isPrimary: true, clientX: 245, clientY: y })
  await waitFor(() => expect(target).toHaveClass('board-column-droppable'))
  fireEvent.pointerUp(handle)
}

async function dragIssueToTarget(target: HTMLElement, key: string, destinationClass: string) {
  const card = screen.getByLabelText(`Draggable issue ${key}: Review the sprint plan`)
  const rect = (x: number, y: number, width: number, height: number) => new DOMRect(x, y, width, height)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    if (this === card) return rect(10, 20, 150, 100)
    if (this === target) return rect(200, 20, 300, 120)
    return rect(0, 0, 0, 0)
  })
  fireEvent.pointerDown(card, { isPrimary: true, button: 0, clientX: 35, clientY: 45 })
  fireEvent.pointerMove(card, { isPrimary: true, clientX: 50, clientY: 45 })
  await waitFor(() => expect(card).toHaveClass('issue-card-dragging'))
  fireEvent.pointerMove(target, { isPrimary: true, clientX: 245, clientY: 75 })
  await waitFor(() => expect(target).toHaveClass(destinationClass))
  fireEvent.pointerUp(target)
}

describe('project board and backlog', () => {
  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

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

  it('creates a sprint from the backlog and exposes it in the board sprint filter', async () => {
    const created = { ...activeSprint, id: 'sprint-new', name: 'December iteration', state: 'planned' as const }
    vi.mocked(createSprint).mockResolvedValue(created)
    vi.mocked(getProjectSprints).mockResolvedValue({ items: [created] })
    renderPage('backlog')

    fireEvent.click(await screen.findByRole('button', { name: 'Create sprint' }))
    fireEvent.change(screen.getByLabelText('Sprint name'), { target: { value: 'December iteration' } })
    fireEvent.change(screen.getByLabelText('Goal (optional)'), { target: { value: 'Ship planned work' } })
    fireEvent.change(screen.getByLabelText('Start date (optional)'), { target: { value: '2026-12-01' } })
    fireEvent.change(screen.getByLabelText('End date (optional)'), { target: { value: '2026-12-14' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Create sprint' }))

    await waitFor(() => expect(vi.mocked(createSprint).mock.calls[0]?.[0]).toEqual({
      project_id: project.id,
      name: 'December iteration',
      goal: 'Ship planned work',
      start_date: '2026-12-01',
      end_date: '2026-12-14',
    }))
    expect(await screen.findByText('December iteration', { selector: 'strong' })).toBeInTheDocument()

    cleanup()
    renderPage('board')
    expect(await screen.findByRole('option', { name: /December iteration.*planned/ })).toBeInTheDocument()
  })

  it('rejects sprint date ranges where the start is after the end', async () => {
    renderPage('backlog')
    fireEvent.click(await screen.findByRole('button', { name: 'Create sprint' }))
    fireEvent.change(screen.getByLabelText('Sprint name'), { target: { value: 'Invalid dates' } })
    fireEvent.change(screen.getByLabelText('Start date (optional)'), { target: { value: '2026-12-15' } })
    fireEvent.change(screen.getByLabelText('End date (optional)'), { target: { value: '2026-12-01' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Create sprint' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Start date cannot be after end date.')
    expect(createSprint).not.toHaveBeenCalled()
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

  it('uses dnd-kit to reorder inside a column without patching status', async () => {
    renderPage('board')
    const anchor = await screen.findByRole('heading', { name: todoIssue.title })
    await dragTo(anchor.closest('article')!.parentElement!.parentElement!, todoSibling.key)

    await waitFor(() => expect(rankIssue).toHaveBeenCalledWith(todoSibling.id, {
      after_id: null,
      before_id: todoIssue.id,
    }))
    expect(updateIssueStatus).not.toHaveBeenCalled()
  })

  it('places a card after the target when dropped on its lower half', async () => {
    renderPage('board')
    const anchor = await screen.findByRole('heading', { name: todoSibling.title })
    await dragTo(anchor.closest('article')!.parentElement!.parentElement!, todoIssue.key, 145)

    await waitFor(() => expect(rankIssue).toHaveBeenCalledWith(todoIssue.id, {
      after_id: todoSibling.id,
      before_id: null,
    }))
    expect(updateIssueStatus).not.toHaveBeenCalled()
  })

  it('patches status before rank when a card is dropped into another column', async () => {
    renderPage('board')
    const inProgressColumn = await screen.findByRole('region', { name: 'In Progress' })
    await dragTo(inProgressColumn)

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
    const inProgressColumn = await screen.findByRole('region', { name: 'In Progress' })
    await dragTo(inProgressColumn)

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
    const inProgressColumn = await screen.findByRole('region', { name: 'In Progress' })
    await dragTo(inProgressColumn)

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

  it('refreshes the saved status if the compensating request fails', async () => {
    vi.mocked(updateIssueStatus)
      .mockResolvedValueOnce({ id: todoIssue.id, status: 'in_progress' })
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
    vi.mocked(rankIssue).mockImplementationOnce(async () => {
      vi.mocked(getProjectIssues).mockResolvedValue([
        { ...todoIssue, status: 'in_progress' }, subtask, todoSibling,
      ])
      throw new Error('Rank neighbors must be adjacent')
    })
    renderPage('board')
    const column = await screen.findByRole('region', { name: 'In Progress' })
    await dragTo(column)

    expect(await screen.findByRole('alert')).toHaveTextContent('previous status could not be confirmed')
    expect(await within(column).findByText(todoIssue.title)).toBeInTheDocument()
    expect(updateIssueStatus).toHaveBeenNthCalledWith(2, todoIssue.id, 'todo')
  })

  it('reports an issue fetch error and allows retrying to an empty board', async () => {
    let failed = false
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'active' && !failed) {
        failed = true
        throw new Error('Issue Service unavailable')
      }
      return []
    })
    renderPage('board')
    expect(await screen.findByRole('alert')).toHaveTextContent('couldn’t load board issues')
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Try again' })))
    await waitFor(() => expect(screen.getAllByText('No issues')).toHaveLength(4), { timeout: 3_000 })
  })

  it('shows backlog issues and sprint sections from the selected project', async () => {
    const backlogIssue = { ...todoIssue, id: 'issue-3', key: 'TEAM-3', title: 'Unscheduled work', sprint_id: null }
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'none') return [backlogIssue]
      return [todoIssue, subtask]
    })

    renderPage('backlog')

    expect(await screen.findByText('Unscheduled work')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Unscheduled work' })).toHaveAttribute(
      'href', `/projects/${project.id}/issues/${backlogIssue.id}`,
    )
    expect(screen.getByRole('link', { name: 'Board' })).toHaveAttribute('href', `/projects/${project.id}/board`)
    const sprintSummary = await screen.findByText('November iteration', { selector: 'strong' })
    expect(sprintSummary).toBeInTheDocument()
    expect(within(sprintSummary.closest('summary')!).getByText('active')).toBeInTheDocument()
    expect(await screen.findByText('Review the sprint plan')).toBeInTheDocument()
  })

  it('assigns a backlog issue using the sprint selector and refreshes both lists', async () => {
    const backlogIssue = { ...todoIssue, sprint_id: null, title: 'Unscheduled work' }
    let assigned = false
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'none') return assigned ? [] : [backlogIssue]
      if (sprint === activeSprint.id || sprint === 'active') return assigned ? [{ ...backlogIssue, sprint_id: activeSprint.id }] : []
      return []
    })
    vi.mocked(updateIssue).mockImplementation(async (id, patch) => {
      assigned = patch.sprint_id === activeSprint.id
      return { ...issueFixture, ...patch, id, project_id: project.id, sprint_id: activeSprint.id }
    })

    renderPage('backlog')
    expect(await screen.findByText('Unscheduled work')).toBeInTheDocument()
    fireEvent.change(screen.getByRole('combobox', { name: 'Move TEAM-1 to sprint' }), {
      target: { value: activeSprint.id },
    })

    await waitFor(() => expect(updateIssue).toHaveBeenCalledWith('issue-1', { sprint_id: activeSprint.id }))
    expect(await screen.findByText('Your backlog is clear. New unscheduled issues will show up here.')).toBeInTheDocument()
    expect(await screen.findByText('Unscheduled work')).toBeInTheDocument()
    expect(screen.getByText('1', { selector: '.sprint-panel .section-count' })).toBeInTheDocument()

    cleanup()
    renderPage('board')
    expect(await screen.findByRole('heading', { name: 'Unscheduled work' })).toBeInTheDocument()
  })

  it.each([
    ['backlog', activeSprint.id],
    ['backlog', 'sprint-2'],
    [activeSprint.id, 'sprint-2'],
    ['sprint-2', activeSprint.id],
    [activeSprint.id, 'backlog'],
    ['sprint-2', 'backlog'],
  ])('drags an issue from %s to %s and keeps that assignment after reload', async (source, destination) => {
    const plannedSprint = { ...activeSprint, id: 'sprint-2', name: 'December iteration', state: 'planned' as const }
    let location = source
    const issueAtLocation = () => ({ ...todoIssue, sprint_id: location === 'backlog' ? null : location })
    vi.mocked(getProjectSprints).mockResolvedValue({ items: [activeSprint, plannedSprint] })
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => {
      if (sprint === 'none') return location === 'backlog' ? [issueAtLocation()] : []
      if (sprint === activeSprint.id || sprint === 'active') return location === activeSprint.id ? [issueAtLocation()] : []
      if (sprint === plannedSprint.id) return location === plannedSprint.id ? [issueAtLocation()] : []
      return []
    })
    vi.mocked(updateIssue).mockImplementation(async (id, patch) => {
      location = patch.sprint_id ?? 'backlog'
      return { ...issueFixture, ...patch, id, project_id: project.id, sprint_id: patch.sprint_id }
    })

    renderPage('backlog')
    await screen.findByLabelText('Draggable issue TEAM-1: Review the sprint plan')
    if (source === plannedSprint.id) {
      fireEvent.click(screen.getByText(plannedSprint.name, { selector: 'strong' }))
    }
    const target = destination === 'backlog'
      ? screen.getByRole('region', { name: 'Backlog drop target' })
      : screen.getByRole('region', {
        name: `Sprint drop target: ${destination === activeSprint.id ? activeSprint.name : plannedSprint.name}`,
      })
    await dragIssueToTarget(target, 'TEAM-1', destination === 'backlog'
      ? 'backlog-drop-target-over'
      : 'sprint-drop-target-over')

    const expectedSprint = destination === 'backlog' ? null : destination
    await waitFor(() => expect(updateIssue).toHaveBeenCalledWith('issue-1', { sprint_id: expectedSprint }))
    expect(location).toBe(expectedSprint ?? 'backlog')

    cleanup()
    renderPage('backlog')
    if (destination === 'backlog') {
      expect(await screen.findByLabelText('Draggable issue TEAM-1: Review the sprint plan')).toBeInTheDocument()
    } else {
      const sprintName = destination === activeSprint.id ? activeSprint.name : plannedSprint.name
      fireEvent.click(await screen.findByText(sprintName, { selector: 'strong' }))
      expect(await screen.findByLabelText('Draggable issue TEAM-1: Review the sprint plan')).toBeInTheDocument()
    }
  })

  it('keeps an issue in its original location when sprint assignment fails', async () => {
    const backlogIssue = { ...todoIssue, sprint_id: null }
    vi.mocked(getProjectIssues).mockImplementation(async ({ sprint }) => sprint === 'none' ? [backlogIssue] : [])
    vi.mocked(updateIssue).mockRejectedValueOnce(new Error('Issue Service unavailable'))
    renderPage('backlog')

    fireEvent.change(await screen.findByRole('combobox', { name: 'Move TEAM-1 to sprint' }), {
      target: { value: activeSprint.id },
    })

    expect(await screen.findByRole('alert')).toHaveTextContent('It remains in its previous location.')
    expect(screen.getByLabelText('Draggable issue TEAM-1: Review the sprint plan')).toBeInTheDocument()
    expect(screen.getByText('1', { selector: '.backlog-section .section-count' })).toBeInTheDocument()
  })
})

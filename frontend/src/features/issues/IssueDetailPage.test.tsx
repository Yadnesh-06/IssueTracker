import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getIssue, getProjectIssues, updateIssue } from '../../api/issues'
import type { IssueDetail } from '../../api/issues'
import { IssueDetailPage } from './IssueDetailPage'

vi.mock('../../api/issues', () => ({
  createIssue: vi.fn(),
  createIssueLink: vi.fn(),
  deleteIssueLink: vi.fn(),
  getIssue: vi.fn(),
  getProjectIssues: vi.fn(),
  updateIssue: vi.fn(),
}))
vi.mock('../projects/useProject', () => ({
  useProject: () => ({
    project: { id: 'project-1', name: 'Demo', key: 'DEMO' },
    isPending: false,
    isError: false,
  }),
}))
vi.mock('../projects/ProjectWorkspace', () => ({
  ProjectWorkspace: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}))
vi.mock('../../hooks/useUsers', () => ({ useUsers: () => ({ data: [] }) }))
vi.mock('../projects/useAssigneeNames', () => ({
  useAssigneeNames: () => ({ nameOf: () => null }),
}))
vi.mock('./ActivityTimeline', () => ({ ActivityTimeline: () => null }))

const issue: IssueDetail = {
  id: 'issue-1',
  project_id: 'project-1',
  key: 'DEMO-1',
  type: 'story',
  title: 'Estimate the work',
  status: 'todo',
  priority: 'none',
  assignee_id: null,
  reporter_id: 'user-1',
  parent_id: null,
  parent_key: null,
  sprint_id: null,
  labels: [],
  story_points: null,
  due_date: null,
  rank: 'a0',
  updated_at: '2026-01-01T00:00:00Z',
  description: null,
  start_date: null,
  created_at: '2026-01-01T00:00:00Z',
  subtasks: [],
  issue_links: [],
}

function renderIssueDetails() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/issues/issue-1']}>
        <Routes>
          <Route path="/issues/:issueId" element={<IssueDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('IssueDetailPage advanced fields', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getIssue).mockResolvedValue(issue)
    vi.mocked(getProjectIssues).mockResolvedValue([])
    vi.mocked(updateIssue).mockResolvedValue({ ...issue, story_points: 0 })
  })

  it('allows setting story points to zero', async () => {
    renderIssueDetails()

    const input = await screen.findByLabelText('Story points')
    expect(input).toHaveAttribute('min', '0')
    fireEvent.change(input, { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(updateIssue).toHaveBeenCalledWith('issue-1', expect.objectContaining({
        story_points: 0,
      }))
    })
  })
})

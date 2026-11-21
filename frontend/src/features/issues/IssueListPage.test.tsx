import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { listIssues } from '../../api/issues'
import { IssueListPage } from './IssueListPage'

vi.mock('../../api/issues', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/issues')>(),
  listIssues: vi.fn(),
}))

it('reads the project and offset from the URL and applies filters and title search at offset zero', async () => {
  vi.mocked(listIssues).mockResolvedValueOnce({
    items: [{
      id: 'issue-id', key: 'TEAM-21', type: 'bug', title: 'Fix the login', status: 'todo',
      priority: 'high', assignee_id: null, reporter_id: 'user-id', parent_id: null,
      parent_key: null, labels: [], story_points: null, due_date: null, rank: 'rank',
      updated_at: '2026-01-01T00:00:00Z',
    }],
    total: 21, limit: 20, offset: 20,
  }).mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })

  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/issues?project=project-id&offset=20&status=todo']}>
        <IssueListPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )

  expect(screen.getByRole('status')).toHaveTextContent('Loading issues')
  expect(await screen.findByRole('link', { name: 'TEAM-21 Fix the login' })).toHaveAttribute('href', '/issues/issue-id')
  expect(listIssues).toHaveBeenCalledWith(expect.objectContaining({
    project: 'project-id', offset: 20, status: ['todo'],
  }), expect.any(AbortSignal))
  expect(screen.getByLabelText('To Do')).toBeChecked()
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()

  fireEvent.change(screen.getByLabelText('Search titles'), { target: { value: 'new title' } })
  fireEvent.click(screen.getByLabelText('Done'))
  fireEvent.click(screen.getByLabelText('High'))
  fireEvent.click(screen.getByLabelText('Bug'))
  fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))

  expect(await screen.findByText('No issues found.')).toBeInTheDocument()
  expect(listIssues).toHaveBeenLastCalledWith({
    project: 'project-id', offset: 0, limit: 20, q: 'new title', status: ['todo', 'done'],
    priority: ['high'], type: ['bug'],
  }, expect.any(AbortSignal))
})

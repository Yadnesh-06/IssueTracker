import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/ApiError'
import { getIssue } from '../../api/issues'
import { IssueDetailPage } from './IssueDetailPage'
import { issueFixture } from './issueFixture'

afterEach(cleanup)

vi.mock('../../api/issues', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/issues')>(),
  getIssue: vi.fn(),
}))

function renderDetail() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/issues/issue-id']}>
        <Routes><Route path="/issues/:issueId" element={<IssueDetailPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

it('loads and renders the issue details and linked subtasks', async () => {
  vi.mocked(getIssue).mockResolvedValue(issueFixture)
  renderDetail()
  expect(screen.getByRole('status')).toHaveTextContent('Loading issue')
  expect(await screen.findByRole('heading', { name: 'Fix login' })).toBeInTheDocument()
  expect(screen.getByText('The login page fails.')).toBeInTheDocument()
  expect(screen.getByText('reporter-id')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'TEAM-22 Check logs' })).toHaveAttribute('href', '/issues/child-id')
  expect(screen.getByRole('link', { name: 'Project TEAM' })).toHaveAttribute('href', '/issues?project=project-id')
})

it('renders the not-found state for a missing issue', async () => {
  vi.mocked(getIssue).mockRejectedValue(new ApiError(404, 'ISSUE_NOT_FOUND', 'Issue not found'))
  renderDetail()
  expect(await screen.findByRole('heading', { name: 'Issue not found' })).toBeInTheDocument()
})

it('shows other API failures with a retry button', async () => {
  vi.mocked(getIssue).mockRejectedValue(new ApiError(403, 'FORBIDDEN', 'Issue access denied'))
  renderDetail()
  expect(await screen.findByRole('alert')).toHaveTextContent('Issue access denied')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
})

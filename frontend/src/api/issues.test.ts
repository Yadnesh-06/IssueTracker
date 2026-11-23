import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch } from './client'
import { createIssueLink, deleteIssue, updateIssueDates, updateIssueStoryPoints } from './issues'

vi.mock('./client', () => ({
  apiFetch: vi.fn(),
}))

it('creates a related issue link using the supported relationship type', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'issue/1' })
  await createIssueLink('issue/1', 'issue-2')
  expect(apiFetch).toHaveBeenCalledWith('/api/issues/issue%2F1/links', {
    method: 'POST',
    body: JSON.stringify({ linked_issue_id: 'issue-2', link_type: 'relates_to' }),
  })
})

it('deletes an issue using an encoded identifier', async () => {
  vi.mocked(apiFetch).mockResolvedValueOnce(undefined)
  await deleteIssue('issue/1')
  expect(apiFetch).toHaveBeenCalledWith('/api/issues/issue%2F1', { method: 'DELETE' })
})

describe('updateIssueStoryPoints', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(apiFetch).mockResolvedValue({ id: 'issue-1', story_points: 0 })
  })

  it('sends zero as a valid story point value', async () => {
    await updateIssueStoryPoints('issue-1', 0)

    expect(apiFetch).toHaveBeenCalledWith('/api/issues/issue-1', {
      method: 'PATCH',
      body: JSON.stringify({ story_points: 0 }),
    })
  })

  it('sends null to clear a story point estimate', async () => {
    await updateIssueStoryPoints('issue-1', null)

    expect(apiFetch).toHaveBeenCalledWith('/api/issues/issue-1', {
      method: 'PATCH',
      body: JSON.stringify({ story_points: null }),
    })
  })
})

describe('updateIssueDates', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(apiFetch).mockResolvedValue({ id: 'issue-1' })
  })

  it('patches both agreed date fields and allows clearing either date', async () => {
    await updateIssueDates('issue-1', {
      start_date: '2026-03-01',
      due_date: null,
    })

    expect(apiFetch).toHaveBeenCalledWith('/api/issues/issue-1', {
      method: 'PATCH',
      body: JSON.stringify({ start_date: '2026-03-01', due_date: null }),
    })
  })
})

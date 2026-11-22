import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch } from './client'
import { updateIssueDates, updateIssueStoryPoints } from './issues'

vi.mock('./client', () => ({
  apiFetch: vi.fn(),
}))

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

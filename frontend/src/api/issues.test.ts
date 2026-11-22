import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch } from './client'
import { updateIssueStoryPoints } from './issues'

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

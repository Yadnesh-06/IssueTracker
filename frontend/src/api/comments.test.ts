import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch } from './client'
import { createIssueComment } from './comments'

vi.mock('./client', () => ({
  apiFetch: vi.fn(),
}))

describe('createIssueComment', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('sends a comment to the issue comments endpoint', async () => {
    vi.mocked(apiFetch).mockResolvedValue({
      id: 'comment-1',
      issue_id: 'issue-1',
      actor_id: 'user-1',
      body: '**Hello**',
      created_at: '2026-11-21T10:00:00Z',
    })

    await createIssueComment('issue-1', { body: '**Hello**' })

    expect(apiFetch).toHaveBeenCalledWith(
      '/api/issues/issue-1/comments',
      {
        method: 'POST',
        body: JSON.stringify({ body: '**Hello**' }),
      },
    )
  })
})

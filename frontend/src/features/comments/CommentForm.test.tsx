import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createIssueComment } from '../../api/comments'
import { CommentForm } from './CommentForm'

vi.mock('../../api/comments', () => ({
  createIssueComment: vi.fn(),
}))

afterEach(() => cleanup())

describe('CommentForm', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('previews Markdown and submits the comment', async () => {
    vi.mocked(createIssueComment).mockResolvedValue({
      id: 'comment-1',
      issue_id: 'issue-1',
      actor_id: 'user-1',
      body: '**Hello**',
      created_at: '2026-11-21T10:00:00Z',
    })

    const onCommentAdded = vi.fn()
    render(
      <CommentForm issueId="issue-1" onCommentAdded={onCommentAdded} />,
    )

    fireEvent.change(screen.getByLabelText('Add a comment'), {
      target: { value: '**Hello**' },
    })

    expect(screen.getByText('Hello').tagName).toBe('STRONG')

    fireEvent.click(screen.getByRole('button', { name: 'Post comment' }))

    await waitFor(() => {
      expect(createIssueComment).toHaveBeenCalledWith('issue-1', {
        body: '**Hello**',
      })
    })

    expect(onCommentAdded).toHaveBeenCalledOnce()
    expect(screen.getByLabelText('Add a comment')).toHaveValue('')
  })

  it('does not submit whitespace-only comments', () => {
    render(<CommentForm issueId="issue-1" />)

    fireEvent.change(screen.getByLabelText('Add a comment'), {
      target: { value: '   ' },
    })

    expect(screen.getByRole('button', { name: 'Post comment' })).toBeDisabled()
    expect(createIssueComment).not.toHaveBeenCalled()
  })

  it('shows an error when submission fails', async () => {
    vi.mocked(createIssueComment).mockRejectedValue(new Error('Network error'))

    render(<CommentForm issueId="issue-1" />)

    fireEvent.change(screen.getByLabelText('Add a comment'), {
      target: { value: 'A comment' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Post comment' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to add comment',
    )
  })
})

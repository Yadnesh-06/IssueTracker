import { useState } from 'react'

import { createIssueComment } from '../../api/comments'
import { CommentMarkdown } from './CommentMarkdown'

type CommentFormProps = {
  issueId: string
  onCommentAdded?: () => void
}

export function CommentForm({
  issueId,
  onCommentAdded,
}: CommentFormProps) {
  const [body, setBody] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (!body.trim() || isSubmitting) {
      return
    }

    setIsSubmitting(true)
    setError(null)

    try {
      await createIssueComment(issueId, { body })
      setBody('')
      onCommentAdded?.()
    } catch {
      setError('Unable to add comment. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <form className="comment-form" onSubmit={handleSubmit}>
      <label htmlFor="issue-comment">Add a comment</label>
      <textarea
        id="issue-comment"
        value={body}
        onChange={(event) => setBody(event.target.value)}
        maxLength={10000}
        rows={5}
        placeholder="Write a comment using Markdown..."
        required
      />

      <div className="comment-preview">
        <strong>Preview</strong>
        {body.trim() ? (
          <CommentMarkdown content={body} />
        ) : (
          <p>Your Markdown preview will appear here.</p>
        )}
      </div>

      {error && <p role="alert">{error}</p>}

      <button type="submit" disabled={!body.trim() || isSubmitting}>
        {isSubmitting ? 'Posting...' : 'Post comment'}
      </button>
    </form>
  )
}

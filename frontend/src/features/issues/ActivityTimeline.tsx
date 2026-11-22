import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import {
  createIssueComment,
  deleteIssueComment,
  getIssueActivity,
  updateIssueComment,
  type ActivityEntry,
} from '../../api/activity'
import { useAuth } from '../../auth/useAuth'
import { MarkdownContent } from './MarkdownContent'

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return 'None'
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

function historyText(entry: ActivityEntry): string {
  const { type, data } = entry
  if (type === 'created') return 'created this issue'
  if (type === 'status_changed') return `changed status from ${displayValue(data.from)} to ${displayValue(data.to)}`
  if (type === 'priority_changed') return `changed priority from ${displayValue(data.from)} to ${displayValue(data.to)}`
  if (type === 'assigned') return 'assigned this issue'
  if (type === 'unassigned') return 'unassigned this issue'
  if (type === 'sprint_changed') return 'changed the sprint'
  if (type === 'labels_changed') return 'changed the labels'
  if (type === 'story_points_changed') return `changed story points from ${displayValue(data.from)} to ${displayValue(data.to)}`
  if (type === 'due_date_changed') return 'changed the due date'
  if (type === 'start_date_changed') return 'changed the start date'
  if (type === 'link_added') return `linked ${displayValue(data.keys)}`
  if (type === 'link_removed') return `removed link to ${displayValue(data.keys)}`
  if (type === 'field_changed') return `updated ${displayValue(data.field)}`
  return type.replaceAll('_', ' ')
}

function ActivityItem({
  entry,
  currentUserId,
  onEdit,
  onDelete,
}: {
  entry: ActivityEntry
  currentUserId?: string
  onEdit: (entry: ActivityEntry) => void
  onDelete: (entry: ActivityEntry) => void
}) {
  const isComment = entry.type === 'comment'
  const isOwner = isComment && entry.actor_id === currentUserId
  const date = new Date(entry.created_at)

  return (
    <article className={`timeline-entry${isComment ? ' timeline-entry-comment' : ''}`}>
      <div className="timeline-entry-marker" aria-hidden="true">{isComment ? 'C' : '•'}</div>
      <div className="timeline-entry-content">
        <div className="timeline-entry-heading">
          <p>
            <strong>{entry.actor_id === currentUserId ? 'You' : 'A teammate'}</strong>{' '}
            {isComment ? 'commented' : historyText(entry)}
          </p>
          <time dateTime={entry.created_at}>{date.toLocaleString()}</time>
        </div>
        {isComment && entry.body && <MarkdownContent source={entry.body} />}
        {isComment && entry.edited_at && <span className="timeline-edited">Edited</span>}
        {isOwner && (
          <div className="timeline-entry-actions">
            <button type="button" onClick={() => onEdit(entry)}>Edit</button>
            <button type="button" onClick={() => onDelete(entry)}>Delete</button>
          </div>
        )}
      </div>
    </article>
  )
}

export function ActivityTimeline({ issueId }: { issueId: string }) {
  const queryClient = useQueryClient()
  const { user } = useAuth()
  const queryKey = ['issueActivity', issueId]
  const activityQuery = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam }) => getIssueActivity(issueId, pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  })
  const [body, setBody] = useState('')
  const [editingComment, setEditingComment] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const refreshActivity = () => queryClient.invalidateQueries({ queryKey })
  const createMutation = useMutation({
    mutationFn: (comment: string) => createIssueComment(issueId, comment),
    onSuccess: async () => {
      setBody('')
      setErrorMessage(null)
      await refreshActivity()
    },
    onError: () => setErrorMessage('Your comment could not be posted. Please try again.'),
  })
  const updateMutation = useMutation({
    mutationFn: ({ id, comment }: { id: string; comment: string }) => updateIssueComment(id, comment),
    onSuccess: async () => {
      setBody('')
      setEditingComment(null)
      setErrorMessage(null)
      await refreshActivity()
    },
    onError: () => setErrorMessage('Your comment could not be saved. Please try again.'),
  })
  const deleteMutation = useMutation({
    mutationFn: (commentId: string) => deleteIssueComment(commentId),
    onSuccess: refreshActivity,
    onError: () => setErrorMessage('Your comment could not be deleted. Please try again.'),
  })

  const entries = activityQuery.data?.pages.flatMap((page) => page.items) ?? []
  const isSaving = createMutation.isPending || updateMutation.isPending

  function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!body.trim()) return
    if (editingComment) updateMutation.mutate({ id: editingComment, comment: body })
    else createMutation.mutate(body)
  }

  function editComment(entry: ActivityEntry) {
    setEditingComment(entry.id)
    setBody(entry.body ?? '')
    setErrorMessage(null)
  }

  function cancelEdit() {
    setEditingComment(null)
    setBody('')
  }

  return (
    <section className="issue-activity" aria-labelledby="issue-activity-title">
      <div className="issue-activity-heading">
        <div>
          <p className="workspace-eyebrow">DISCUSSION &amp; CHANGES</p>
          <h2 id="issue-activity-title">Activity</h2>
        </div>
        <span className="timeline-count">{entries.length} entries loaded</span>
      </div>

      <form className="timeline-comment-form" onSubmit={submitComment}>
        <label htmlFor="timeline-comment-body">{editingComment ? 'Edit comment' : 'Add a comment'}</label>
        <textarea
          id="timeline-comment-body"
          value={body}
          maxLength={10_000}
          rows={4}
          onChange={(event) => setBody(event.target.value)}
          placeholder="Write a comment. Markdown is supported."
          required
        />
        <div className="timeline-form-footer">
          <span>Markdown supported · {body.length}/10000</span>
          <div>
            {editingComment && <button className="workspace-quiet-button" type="button" onClick={cancelEdit}>Cancel</button>}
            <button className="timeline-submit-button" type="submit" disabled={!body.trim() || isSaving}>
              {isSaving ? 'Saving…' : editingComment ? 'Save comment' : 'Comment'}
            </button>
          </div>
        </div>
      </form>
      {errorMessage && <p className="workspace-inline-error" role="alert">{errorMessage}</p>}

      {activityQuery.isPending && <p className="workspace-state" role="status">Loading activity…</p>}
      {activityQuery.isError && <p className="workspace-state workspace-state-error" role="alert">Activity could not be loaded.</p>}
      {activityQuery.isSuccess && entries.length === 0 && <p className="timeline-empty">No activity yet.</p>}
      {entries.length > 0 && (
        <div className="timeline-list">
          {entries.map((entry) => (
            <ActivityItem
              key={entry.id}
              entry={entry}
              currentUserId={user?.id}
              onEdit={editComment}
              onDelete={(item) => deleteMutation.mutate(item.id)}
            />
          ))}
        </div>
      )}
      {activityQuery.hasNextPage && (
        <button
          className="timeline-load-more"
          type="button"
          disabled={activityQuery.isFetchingNextPage}
          onClick={() => void activityQuery.fetchNextPage()}
        >
          {activityQuery.isFetchingNextPage ? 'Loading…' : 'Load older activity'}
        </button>
      )}
    </section>
  )
}

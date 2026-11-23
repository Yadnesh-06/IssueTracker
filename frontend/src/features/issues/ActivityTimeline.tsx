import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'

import { ApiError } from '../../api/ApiError'
import {
  createIssueWorklog,
  createIssueComment,
  deleteIssueComment,
  getIssueActivity,
  getIssueParticipants,
  updateIssueComment,
  type ActivityFilter,
  type ActivityEntry,
} from '../../api/activity'
import { getUsersByIds, type UserSummary } from '../../api/users'
import { useAuth } from '../../auth/useAuth'
import { useUsers } from '../../hooks/useUsers'
import { issueActivityQueryKey, issueActivitySyncKey } from './activityRefresh'
import { MarkdownContent } from './MarkdownContent'

const ACTIVITY_REFRESH_MS = 5_000
const PARTICIPANTS_REFRESH_MS = 30_000
const IDENTITIES_REFRESH_MS = 60_000

function isAccessDenied(error: unknown): boolean {
  return error instanceof ApiError && [401, 403, 404].includes(error.status)
}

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
  if (type === 'due_date_changed') return `changed the due date from ${displayValue(data.from)} to ${displayValue(data.to)}`
  if (type === 'start_date_changed') return `changed the start date from ${displayValue(data.from)} to ${displayValue(data.to)}`
  if (type === 'link_added') return `linked ${displayValue(data.keys)}`
  if (type === 'link_removed') return `removed link to ${displayValue(data.keys)}`
  if (type === 'field_changed') return `updated ${displayValue(data.field)}`
  if (type === 'worklog') return `logged ${displayValue(data.minutes)} minutes`
  return type.replaceAll('_', ' ')
}

function identityLabel(identity?: UserSummary): string {
  return identity?.display_name?.trim() || identity?.username?.trim() || 'Unavailable user'
}

function encodeMentionHandles(body: string, selectedUsers: UserSummary[], identities?: Map<string, UserSummary>): string {
  const usersByUsername = new Map([...identities?.values() ?? [], ...selectedUsers].flatMap((candidate) =>
    candidate.username ? [[candidate.username.toLowerCase(), candidate.id] as const] : []))
  return body.replace(/(^|\s)@([\w.-]{2,64})(?=$|\s|[.,!?])/g, (token, prefix: string, username: string) => {
    const userId = usersByUsername.get(username.toLowerCase())
    return userId ? `${prefix}@[${userId}]` : token
  })
}

function displayMentionTokens(body: string, identities: Map<string, UserSummary>): string {
  return body.replace(/@\[([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})\]/gi,
    (_token, userId: string) => `@${identities.get(userId)?.username || identityLabel(identities.get(userId))}`)
}

function CommentInput({ label, body, onChange, onMentionSelected, disabled, autoFocus }: {
  label: string
  body: string
  onChange: (body: string) => void
  onMentionSelected?: (candidate: UserSummary) => void
  disabled?: boolean
  autoFocus?: boolean
}) {
  const id = useId()
  const [mentionSearch, setMentionSearch] = useState<{ query: string; start: number; end: number } | null>(null)
  const commentInput = useRef<HTMLTextAreaElement>(null)
  const mentionQuery = useUsers(body && !disabled ? mentionSearch?.query ?? '' : '')

  function updateCommentBody(value: string, cursor: number) {
    onChange(value)
    const match = /(?:^|\s)@([\w.-]{2,64})$/.exec(value.slice(0, cursor))
    if (!match) {
      setMentionSearch(null)
      return
    }
    const start = cursor - match[1].length - 1
    setMentionSearch({ query: match[1], start, end: cursor })
  }

  function insertMention(candidate: UserSummary) {
    if (!mentionSearch) return
    const token = `@${candidate.username}`
    const nextBody = body.slice(0, mentionSearch.start) + token + body.slice(mentionSearch.end)
    const nextCursor = mentionSearch.start + token.length
    onChange(nextBody)
    onMentionSelected?.(candidate)
    setMentionSearch(null)
    requestAnimationFrame(() => commentInput.current?.setSelectionRange(nextCursor, nextCursor))
  }

  return (
    <>
      <label htmlFor={id}>{label}</label>
      <textarea
        id={id}
        ref={commentInput}
        value={body}
        disabled={disabled}
        autoFocus={autoFocus}
        maxLength={10_000}
        rows={4}
        onChange={(event) => updateCommentBody(event.target.value, event.currentTarget.selectionStart)}
        placeholder="Write a comment. Markdown is supported."
        required
      />
      {body && !disabled && mentionSearch && mentionQuery.data && mentionQuery.data.length > 0 && (
        <div className="mention-suggestions" role="listbox" aria-label="Mention users">
          {mentionQuery.data.map((candidate) => (
            <button
              type="button"
              role="option"
              aria-selected="false"
              key={candidate.id}
              onClick={() => insertMention(candidate)}
            >
              {candidate.profile_picture_url
                ? <img className="mention-suggestion-avatar" src={candidate.profile_picture_url} alt="" />
                : <span className="mention-suggestion-avatar mention-suggestion-avatar-fallback" aria-hidden="true">
                    {(candidate.display_name || candidate.username).slice(0, 1).toUpperCase()}
                  </span>}
              <strong>{candidate.display_name || candidate.username}</strong>
              <span>@{candidate.username}</span>
            </button>
          ))}
        </div>
      )}
    </>
  )
}

function InlineCommentEditor({ entry, identities, onClose, onSaved }: {
  entry: ActivityEntry
  identities: Map<string, UserSummary>
  onClose: () => void
  onSaved: () => Promise<unknown>
}) {
  const [draft, setDraft] = useState(displayMentionTokens(entry.body ?? '', identities))
  const selectedUsers = useRef<UserSummary[]>([])
  const submitting = useRef(false)
  const save = useMutation({
    mutationFn: (body: string) => updateIssueComment(entry.id, encodeMentionHandles(body, selectedUsers.current, identities)),
    onSuccess: async () => {
      await onSaved()
      onClose()
    },
    onSettled: () => { submitting.current = false },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft.trim() || submitting.current) return
    submitting.current = true
    save.mutate(draft)
  }

  return (
    <form className="timeline-comment-form timeline-inline-editor" onSubmit={submit}>
      <CommentInput label="Edit comment" body={draft} onChange={setDraft}
        onMentionSelected={(candidate) => { selectedUsers.current.push(candidate) }} disabled={save.isPending} autoFocus />
      {save.isError && (
        <p className="workspace-inline-error" role="alert">Your comment could not be saved. Please try again.</p>
      )}
      <div className="timeline-inline-actions">
        <button className="timeline-submit-button" type="submit" disabled={!draft.trim() || save.isPending}>
          {save.isPending ? 'Saving…' : 'Save Changes'}
        </button>
        <button className="workspace-quiet-button" type="button" onClick={onClose} disabled={save.isPending}>
          Cancel
        </button>
      </div>
    </form>
  )
}

function ActivityItem({
  entry,
  identities,
  identity,
  avatarUrl,
  currentUserId,
  onSaved,
  onDelete,
}: {
  entry: ActivityEntry
  identities: Map<string, UserSummary>
  identity?: UserSummary
  avatarUrl?: string | null
  currentUserId?: string
  onSaved: () => Promise<unknown>
  onDelete: (entry: ActivityEntry) => void
}) {
  const [editing, setEditing] = useState(false)
  const [failedAvatarUrl, setFailedAvatarUrl] = useState<string>()
  const authorName = identityLabel(identity)
  const initials = identity?.username && authorName
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.slice(0, 1).toUpperCase())
    .join('')
  const isComment = entry.type === 'comment'
  const isOwner = isComment && entry.actor_id === currentUserId
  const showEditor = isOwner && editing
  const timestamp = entry.type === 'worklog' && typeof entry.data.started_at === 'string'
    ? entry.data.started_at
    : entry.created_at
  const date = new Date(timestamp)

  return (
    <article className={`timeline-entry${isComment ? ' timeline-entry-comment' : ''}`}>
      <div className="timeline-entry-marker" aria-hidden="true">
        {avatarUrl && avatarUrl !== failedAvatarUrl
          ? <img src={avatarUrl} alt="" onError={() => setFailedAvatarUrl(avatarUrl)} />
          : initials || '?'}
      </div>
      <div className="timeline-entry-content">
        <div className="timeline-entry-heading">
          <p>
            <strong>{authorName}</strong>{' '}
            {isComment ? 'commented' : historyText(entry)}
          </p>
          <time dateTime={timestamp}>{date.toLocaleString()}</time>
        </div>
        {showEditor
          ? <InlineCommentEditor entry={entry} identities={identities} onClose={() => setEditing(false)} onSaved={onSaved} />
          : (isComment || entry.type === 'worklog') && entry.body && <MarkdownContent source={isComment ? displayMentionTokens(entry.body, identities) : entry.body} />}
        {isComment && entry.edited_at && <span className="timeline-edited">Edited</span>}
        {isOwner && !showEditor && (
          <div className="timeline-entry-actions">
            <button type="button" onClick={() => setEditing(true)}>Edit</button>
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
  const [filter, setFilter] = useState<ActivityFilter>('all')
  const queryKey = [...issueActivityQueryKey(issueId), filter]
  const participantsKey = ['issueParticipants', issueId]
  const activityQuery = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam, signal }) => getIssueActivity(issueId, pageParam, filter, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    refetchInterval: (query) => (
      isAccessDenied(query.state.error) || isAccessDenied(queryClient.getQueryState(participantsKey)?.error)
        ? false : ACTIVITY_REFRESH_MS
    ),
    refetchIntervalInBackground: false,
    retry: false,
  })
  const syncState = useQuery({
    queryKey: issueActivitySyncKey(issueId),
    queryFn: async () => false,
    initialData: false,
    enabled: false,
  })
  const participantsQuery = useQuery({
    queryKey: participantsKey,
    queryFn: ({ signal }) => getIssueParticipants(issueId, signal),
    enabled: !isAccessDenied(activityQuery.error),
    refetchInterval: (query) => isAccessDenied(query.state.error) ? false : PARTICIPANTS_REFRESH_MS,
    refetchIntervalInBackground: false,
    retry: false,
  })
  const accessDenied = isAccessDenied(activityQuery.error) || isAccessDenied(participantsQuery.error)
  useEffect(() => {
    if (!accessDenied) return
    void queryClient.cancelQueries({ queryKey: issueActivityQueryKey(issueId) })
    void queryClient.cancelQueries({ queryKey: ['issueParticipants', issueId], exact: true })
    void queryClient.cancelQueries({ queryKey: ['issueActivityIdentities', issueId] })
  }, [accessDenied, issueId, queryClient])
  // Start at the newest page so new comments are visible at any cursor depth.
  // Keep the newest copy of each entry and render the result in chronological order.
  const entriesById = new Map<string, ActivityEntry>()
  for (const page of activityQuery.data?.pages ?? []) {
    for (const entry of page.items) {
      if (!entriesById.has(entry.id)) entriesById.set(entry.id, entry)
    }
  }
  const entries = [...entriesById.values()].reverse()
  const participantIds = participantsQuery.data?.participants ?? []
  const mentionedIds = entries.flatMap((entry) => {
    const ids = entry.data.mentioned_user_ids
    return Array.isArray(ids) ? ids.filter((id): id is string => typeof id === 'string') : []
  })
  const identityIds = [...new Set([...participantIds, ...entries.map((entry) => entry.actor_id), ...mentionedIds])].sort()
  const identitiesQuery = useQuery({
    queryKey: ['issueActivityIdentities', issueId, identityIds],
    queryFn: ({ signal }) => getUsersByIds(identityIds, signal),
    enabled: !accessDenied && !activityQuery.isPending && !participantsQuery.isPending && identityIds.length > 0,
    staleTime: 5 * 60_000,
    refetchInterval: accessDenied ? false : IDENTITIES_REFRESH_MS,
    refetchIntervalInBackground: false,
    retry: false,
  })
  const identities = new Map(identitiesQuery.data?.map((identity) => [identity.id, identity]))
  if (user?.status === 'active' && identityIds.includes(user.id) && !identities.has(user.id)) {
    identities.set(user.id, user)
  }
  const [body, setBody] = useState('')
  const selectedMentionUsers = useRef<UserSummary[]>([])
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [worklogMinutes, setWorklogMinutes] = useState('')
  const [worklogBody, setWorklogBody] = useState('')
  const [worklogStartedAt, setWorklogStartedAt] = useState(() => {
    const localDate = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000)
    return localDate.toISOString().slice(0, 16)
  })
  const refreshActivity = () => Promise.all([
    queryClient.invalidateQueries({
      queryKey: issueActivityQueryKey(issueId),
      refetchType: 'all',
    }),
    queryClient.invalidateQueries({ queryKey: participantsKey }),
  ])
  const createMutation = useMutation({
    mutationFn: ({ comment }: { comment: string }) => createIssueComment(issueId, encodeMentionHandles(comment, selectedMentionUsers.current)),
    onSuccess: async (_entry, variables) => {
      setBody((draft) => draft === variables.comment ? '' : draft)
      setErrorMessage(null)
      await refreshActivity()
    },
    onError: () => setErrorMessage('Your comment could not be posted. Please try again.'),
  })
  const deleteMutation = useMutation({
    mutationFn: (commentId: string) => deleteIssueComment(commentId),
    onSuccess: refreshActivity,
    onError: () => setErrorMessage('Your comment could not be deleted. Please try again.'),
  })
  const worklogMutation = useMutation({
    mutationFn: () => createIssueWorklog(issueId, {
      minutes: Number(worklogMinutes),
      body: worklogBody.trim() || null,
      started_at: new Date(worklogStartedAt).toISOString(),
    }),
    onSuccess: async () => {
      setWorklogMinutes('')
      setWorklogBody('')
      setErrorMessage(null)
      await refreshActivity()
    },
    onError: () => setErrorMessage('Your worklog could not be saved. Please try again.'),
  })


  function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!body.trim() || createMutation.isPending) return
    createMutation.mutate({ comment: body })
  }

  if (accessDenied) {
    return <p className="workspace-state workspace-state-error" role="alert">Issue activity is unavailable.</p>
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

      <section className="timeline-participants" aria-label="Issue participants">
        <h3>Participants</h3>
        {participantsQuery.isPending || (identitiesQuery.isPending && identitiesQuery.isFetching)
          ? <span className="workspace-muted">Loading…</span>
          : participantsQuery.isError ? <span className="workspace-muted">Unable to load participants</span>
            : participantIds.length ? (
              <div className="participant-list">
                {participantIds.map((id) => (
                  <span className="participant-chip" key={id}>
                    {identityLabel(identities.get(id))}
                  </span>
                ))}
              </div>
            ) : <span className="workspace-muted">No participants yet</span>}
      </section>

      <div className="activity-filter-tabs" role="tablist" aria-label="Activity type">
        <button type="button" role="tab" aria-selected={filter === 'all'} onClick={() => setFilter('all')}>All activity</button>
        <button type="button" role="tab" aria-selected={filter === 'worklog'} onClick={() => setFilter('worklog')}>Worklogs</button>
      </div>
      {syncState.data && (
        <p className="activity-sync-message" role="status">
          Recent issue changes are syncing to the activity timeline…
        </p>
      )}

      <form className="timeline-comment-form" onSubmit={submitComment}>
        <CommentInput label="Add a comment" body={body} onChange={setBody}
          onMentionSelected={(candidate) => { selectedMentionUsers.current.push(candidate) }} />
        <div className="timeline-form-footer">
          <span>Markdown supported · {body.length}/10000</span>
          <div>
            <button className="timeline-submit-button" type="submit" disabled={!body.trim() || createMutation.isPending}>
              {createMutation.isPending ? 'Saving…' : 'Comment'}
            </button>
          </div>
        </div>
      </form>
      {filter === 'worklog' && (
        <form
          className="timeline-worklog-form"
          onSubmit={(event) => {
            event.preventDefault()
            if (Number(worklogMinutes) >= 1 && Number(worklogMinutes) <= 1440) worklogMutation.mutate()
          }}
        >
          <h3>Log work</h3>
          <div className="worklog-fields">
            <label>Minutes<input type="number" min="1" max="1440" required value={worklogMinutes} onChange={(event) => setWorklogMinutes(event.target.value)} /></label>
            <label>Started at<input type="datetime-local" required value={worklogStartedAt} onChange={(event) => setWorklogStartedAt(event.target.value)} /></label>
          </div>
          <label>Description<textarea rows={2} maxLength={10_000} value={worklogBody} onChange={(event) => setWorklogBody(event.target.value)} /></label>
          <button className="timeline-submit-button" type="submit" disabled={!worklogMinutes || worklogMutation.isPending}>
            {worklogMutation.isPending ? 'Saving…' : 'Save worklog'}
          </button>
        </form>
      )}
      {filter === 'worklog' && activityQuery.data?.pages[0]?.worklog_total_minutes != null && (
        <p className="worklog-total">Total logged: {activityQuery.data.pages[0].worklog_total_minutes} minutes</p>
      )}
      {errorMessage && <p className="workspace-inline-error" role="alert">{errorMessage}</p>}

      {activityQuery.isPending && <p className="workspace-state" role="status">Loading activity…</p>}
      {activityQuery.isError && (
        <p className="workspace-state workspace-state-error" role="alert">
          {activityQuery.data ? 'Activity could not be refreshed.' : 'Activity could not be loaded.'}
        </p>
      )}
      {activityQuery.isSuccess && entries.length === 0 && <p className="timeline-empty">No activity yet.</p>}
      {activityQuery.hasNextPage && (
        <button
          className="timeline-load-more"
          type="button"
          disabled={activityQuery.isFetching}
          onClick={() => void activityQuery.fetchNextPage({ cancelRefetch: false })}
        >
          {activityQuery.isFetchingNextPage ? 'Loading…' : 'Load older activity'}
        </button>
      )}
      {entries.length > 0 && (
        <div className="timeline-list">
          {entries.map((entry) => (
            <ActivityItem
              key={entry.id}
              entry={entry}
              identities={identities}
              identity={identities.get(entry.actor_id)}
              avatarUrl={entry.actor_id === user?.id
                ? user.profile_picture_url ?? identities.get(entry.actor_id)?.profile_picture_url
                : identities.get(entry.actor_id)?.profile_picture_url}
              currentUserId={user?.id}
              onSaved={refreshActivity}
              onDelete={(item) => deleteMutation.mutate(item.id)}
            />
          ))}
        </div>
      )}
    </section>
  )
}

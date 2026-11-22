import { useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { getProjectMembers } from '../../api/projects'
import { getUsersByIds, type UserSummary } from '../../api/users'
import { WorkError } from '../../components/WorkError'

function label(user: UserSummary) {
  return user.display_name && user.display_name !== user.username
    ? `${user.display_name} (@${user.username})`
    : (user.username ?? '')
}

export function IssueAssignee({ projectId, value, onChange }: {
  projectId: string
  value: string | null
  onChange: (id: string | null) => void
}) {
  const id = useId()
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState(false)
  const members = useQuery({
    queryKey: ['project-members', projectId],
    queryFn: ({ signal }) => getProjectMembers(projectId, signal),
    enabled: open || Boolean(value),
    retry: false,
  })
  const memberIds = members.data?.map((member) => member.user_id).sort() ?? []
  const users = useQuery({
    queryKey: ['project-member-identities', memberIds],
    queryFn: () => getUsersByIds(memberIds),
    enabled: Boolean(members.data) && !members.isError && (open || Boolean(value)),
    retry: false,
  })
  // Auth only returns usernames for active users. Inactive results are masked.
  const eligible = users.data?.filter((user) => user.username && memberIds.includes(user.id)) ?? []
  const selected = eligible.find((user) => user.id === value)
  const term = search.trim().toLowerCase()
  const matches = eligible.filter((user) =>
    [user.username, user.display_name].some((part) => part?.toLowerCase().includes(term)),
  ).slice(0, 10)
  const error = members.error ?? users.error
  const loading = (open || value) && (members.isPending || users.isPending) && !error

  return (
    <div onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget)) {
        setOpen(false)
        setSearch('')
      }
    }}>
      <label htmlFor={id}>Assignee</label>
      <input id={id} type="search" value={open ? search : selected ? label(selected) : ''}
        placeholder="Search project members" aria-controls={open && matches.length ? `${id}-results` : undefined}
        onFocus={() => setOpen(true)}
        onChange={(event) => { setSearch(event.target.value); setOpen(true) }}
        onKeyDown={(event) => {
          if (event.key === 'Escape') { setOpen(false); setSearch('') }
          if (event.key === 'Enter' && open) {
            event.preventDefault()
            if (!error && matches.length === 1) {
              onChange(matches[0].id)
              setOpen(false)
              setSearch('')
            }
          }
        }} />
      {open && selected && <p>Selected: {label(selected)}</p>}
      {value && <button type="button" onClick={() => { onChange(null); setSearch(''); setOpen(false) }}>
        Clear assignee
      </button>}
      {loading && <p role="status">Loading project members…</p>}
      {error && <WorkError error={error} fallback="Unable to load project members."
        retry={() => void (members.isError ? members.refetch() : users.refetch())} />}
      {value && !selected && !loading && !error && <p>Current assignee is unavailable.</p>}
      {open && !error && !loading && (
        matches.length ? <ul id={`${id}-results`} aria-label="Matching project members" className="project-member-list">
          {matches.map((user) => <li key={user.id}>
            <button type="button" onClick={() => { onChange(user.id); setSearch(''); setOpen(false) }}>
              {label(user)}
            </button>
          </li>)}
        </ul> : <p role="status">No matching project members.</p>
      )}
    </div>
  )
}


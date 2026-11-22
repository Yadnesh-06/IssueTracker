import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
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
  const [activeIndex, setActiveIndex] = useState(-1)
  const root = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const activeOption = useRef<HTMLLIElement>(null)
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

  const listId = `${id}-results`
  const showOptions = open && !loading && !error && matches.length > 0
  const active = showOptions ? matches[activeIndex] : undefined

  useEffect(() => {
    if (!open) return
    function closeOnOutsidePointer(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) {
        close()
      }
    }
    document.addEventListener('pointerdown', closeOnOutsidePointer)
    return () => document.removeEventListener('pointerdown', closeOnOutsidePointer)
  }, [open])

  useEffect(() => {
    activeOption.current?.scrollIntoView?.({ block: 'nearest' })
  }, [active?.id])

  function close() {
    setOpen(false)
    setSearch('')
    setActiveIndex(-1)
  }

  function select(userId: string | null) {
    onChange(userId)
    input.current?.focus()
    close()
  }

  return (
    <div ref={root} className="issue-assignee"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) close()
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open) {
          event.preventDefault()
          input.current?.focus()
          close()
        }
      }}>
      <label htmlFor={id}>Assignee</label>
      <div className="issue-assignee-anchor">
        <div className="issue-assignee-control">
          <input ref={input} id={id} type="search" role="combobox"
            autoComplete="off" aria-autocomplete="list" aria-expanded={open}
            aria-controls={showOptions ? listId : undefined}
            aria-activedescendant={active ? `${listId}-${activeIndex}` : undefined}
            value={open ? search : selected ? label(selected) : ''}
            placeholder="Search project members"
            onFocus={() => setOpen(true)}
            onClick={() => setOpen(true)}
            onChange={(event) => {
              setSearch(event.target.value)
              setActiveIndex(-1)
              setOpen(true)
            }}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault()
                setOpen(true)
                const step = event.key === 'ArrowDown' ? 1 : -1
                if (!error && !loading && matches.length) {
                  setActiveIndex((index) => index < 0
                    ? (step > 0 ? 0 : matches.length - 1)
                    : Math.max(0, Math.min(matches.length - 1, index + step)))
                }
              } else if (event.key === 'Enter' && open) {
                event.preventDefault()
                if (active) select(active.id)
              }
            }} />
          {value && <button type="button" className="issue-assignee-clear" aria-label="Clear assignee"
            onClick={() => select(null)}><span aria-hidden="true">?</span></button>}
        </div>
        {open && (
          <div className="issue-assignee-dropdown">
            {loading && <p role="status">Loading project members?</p>}
            {error && <WorkError error={error} fallback="Unable to load project members."
              retry={() => void (members.isError ? members.refetch() : users.refetch())} />}
            {showOptions && (
              <ul id={listId} role="listbox" aria-label="Matching project members">
                {matches.map((user, index) => {
                  const name = user.display_name || user.username || ''
                  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase()
                  return (
                    <li key={user.id} id={`${listId}-${index}`} role="option" aria-label={label(user)}
                      aria-selected={index === activeIndex}
                      ref={index === activeIndex ? activeOption : undefined}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => select(user.id)}>
                      <span className="issue-assignee-avatar" aria-hidden="true">{initials}</span>
                      <span className="issue-assignee-identity">
                        <strong>{name}</strong>
                        {user.display_name && user.display_name !== user.username && <small>(@{user.username})</small>}
                      </span>
                    </li>
                  )
                })}
              </ul>
            )}
            {!error && !loading && !matches.length && <p role="status">No matching project members.</p>}
          </div>
        )}
      </div>
      {value && !selected && !loading && !error && <p>Current assignee is unavailable.</p>}
    </div>
  )
}

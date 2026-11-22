import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '../../api/ApiError'
import {
  addProjectMember,
  getProjectMembers,
  removeProjectMember,
  type Project,
  type ProjectMember,
} from '../../api/projects'
import { getUsersByIds, searchUsers, type UserSearchResult } from '../../api/users'
import { useAuth } from '../../auth/useAuth'
import { WorkError } from '../../components/WorkError'
import { ProjectWorkspace } from './ProjectWorkspace'
import { useProject } from './useProject'

function userLabel(user: { display_name?: string | null; username?: string | null }) {
  return user.display_name && user.username && user.display_name !== user.username
    ? `${user.display_name} (@${user.username})`
    : user.display_name || user.username || 'Unavailable account'
}

function AddMembersDialog({ projectId, members, refresh, close }: {
  projectId: string
  members: ProjectMember[]
  refresh: () => Promise<void>
  close: (message?: string) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const submitting = useRef(false)
  const [query, setQuery] = useState('')
  const [debounced, setDebounced] = useState('')
  const [selected, setSelected] = useState<UserSearchResult[]>([])
  const [result, setResult] = useState<{ added: number; failures: string[] }>()
  const term = query.trim()
  const searching = term.length >= 2 && term === debounced
  const existing = new Set(members.map((member) => member.user_id))
  const eligible = selected.filter((user) => !existing.has(user.id))
  const suggestions = useQuery({
    queryKey: ['project-member-search', debounced],
    queryFn: ({ signal }) => searchUsers(debounced, signal),
    enabled: searching,
    retry: false,
  })
  const mutation = useMutation({
    mutationFn: async (users: UserSearchResult[]) => {
      const outcomes = await Promise.allSettled(
        users.map((user) => addProjectMember(projectId, user.id)),
      )
      await refresh()
      return outcomes.flatMap((outcome, index) => outcome.status === 'rejected'
        ? [{ user: users[index], error: outcome.reason as unknown }]
        : [])
    },
  })

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    input.current?.focus()
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(term), 300)
    return () => window.clearTimeout(timer)
  }, [term])

  function dismiss() {
    if (submitting.current) return
    dialog.current?.close()
    close()
  }

  async function submit() {
    if (submitting.current || !eligible.length) return
    submitting.current = true
    try {
      const failed = await mutation.mutateAsync(eligible)
      const added = eligible.length - failed.length
      if (failed.length === 0) {
        dialog.current?.close()
        close(`Added ${added} ${added === 1 ? 'member' : 'members'}.`)
      } else {
        setSelected(failed.map(({ user }) => user))
        setResult({
          added,
          failures: failed.map(({ user, error }) =>
            `${userLabel(user)}: ${error instanceof ApiError ? error.message : 'Unable to add member.'}`,
          ),
        })
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <dialog ref={dialog} className="work-dialog" aria-labelledby="add-members-title"
      onCancel={(event) => { event.preventDefault(); dismiss() }}>
      <div className="work-dialog-heading"><h2 id="add-members-title">Add members</h2></div>
      <form className="work-form" onSubmit={(event) => { event.preventDefault(); void submit() }}>
        <div className="work-dialog-body">
          <label>
            Search users
            <input ref={input} type="search" value={query} maxLength={64}
              onChange={(event) => setQuery(event.target.value)} />
          </label>
          {term.length < 2 && <p>Enter at least two characters.</p>}
          {searching && suggestions.isFetching && <p role="status">Searching users…</p>}
          {searching && suggestions.isError && <WorkError error={suggestions.error}
            fallback="Unable to search users." retry={() => void suggestions.refetch()} />}
          {searching && suggestions.isSuccess && !suggestions.data.length && <p>No matching users.</p>}
          {searching && suggestions.isSuccess && suggestions.data.length > 0 && (
            <ul aria-label="Search results" className="project-member-list">
              {suggestions.data.map((user) => {
                const isMember = existing.has(user.id)
                return (
                  <li key={user.id}>
                    <label>
                      <input type="checkbox" disabled={isMember || mutation.isPending}
                        checked={isMember || selected.some((candidate) => candidate.id === user.id)}
                        onChange={(event) => {
                          const checked = event.target.checked
                          setSelected((previous) => checked
                            ? [...previous, user]
                            : previous.filter((candidate) => candidate.id !== user.id))
                        }} />
                      {userLabel(user)}{isMember && ' · Already a member'}
                    </label>
                  </li>
                )
              })}
            </ul>
          )}
          {selected.length > 0 && (
            <ul aria-label="Selected users" className="project-member-list">
              {selected.map((user) => <li key={user.id}>
                <button type="button" className="work-secondary" disabled={mutation.isPending}
                  onClick={() => setSelected((previous) => previous.filter((candidate) => candidate.id !== user.id))}>
                  Remove {userLabel(user)} from selection
                </button>
              </li>)}
            </ul>
          )}
          {result && <div className="work-error" role="alert">
            <p>Added {result.added}. Failed to add {result.failures.length}.</p>
            <ul>{result.failures.map((failure) => <li key={failure}>{failure}</li>)}</ul>
          </div>}
        </div>
        <div className="work-actions work-dialog-actions">
          <button type="button" className="work-secondary" onClick={dismiss} disabled={mutation.isPending}>Cancel</button>
          <button type="submit" className="work-primary" disabled={!eligible.length || mutation.isPending}>
            {mutation.isPending ? 'Adding members…' : 'Add members'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

function ProjectMembers({ project }: { project: Project }) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [notice, setNotice] = useState<string>()
  const addButton = useRef<HTMLButtonElement>(null)
  const queryKey = ['project-members', project.id]
  const members = useQuery({
    queryKey,
    queryFn: ({ signal }) => getProjectMembers(project.id, signal),
    retry: false,
  })
  const memberIds = members.data?.map((member) => member.user_id).sort() ?? []
  const identities = useQuery({
    queryKey: ['project-member-identities', memberIds],
    queryFn: () => getUsersByIds(memberIds),
    enabled: memberIds.length > 0 && !members.isError,
  })
  const users = new Map(identities.data?.map((identity) => [identity.id, identity]))
  const isAdmin = members.data?.some((member) => member.user_id === user?.id && member.role === 'admin')
  const refresh = () => queryClient.invalidateQueries({ queryKey })
  const remove = useMutation({
    mutationFn: (userId: string) => removeProjectMember(project.id, userId),
    onSuccess: async () => {
      await refresh()
      setNotice('Member removed.')
    },
    onError: () => void refresh(),
  })

  if (members.isPending) return <p role="status">Loading members…</p>
  if (members.isError) return <>
    <WorkError error={members.error} fallback="Unable to load project members." retry={() => void refresh()} />
    <Link to="/projects">Back to projects</Link>
  </>

  return (
    <ProjectWorkspace project={project} view="members">
      <section className="project-members-view work-panel">
        <div className="work-heading">
          <h2>Members</h2>
          {isAdmin && <button ref={addButton} type="button" className="work-primary"
            onClick={() => { setNotice(undefined); setAdding(true) }}>Add member</button>}
        </div>
        {notice && <p role="status">{notice}</p>}
        {identities.isPending && <p role="status">Loading member names…</p>}
        {identities.isError && <WorkError error={identities.error}
          fallback="Unable to load member names." retry={() => void identities.refetch()} />}
        {remove.isError && <WorkError error={remove.error} fallback="Unable to remove member." />}
        <ul aria-label="Project members" className="project-member-list">
          {members.data.map((member) => {
            const identity = users.get(member.user_id)
            const name = identity ? userLabel(identity) : member.user_id
            return <li key={member.id} className="project-member-row">
              <span>{name}</span>
              <span>{member.role === 'admin' ? 'Admin' : 'Member'}</span>
              {isAdmin && member.role === 'member' && <button type="button" className="work-secondary"
                aria-label={`Remove ${name}`} disabled={remove.isPending}
                onClick={() => {
                  if (window.confirm(`Remove ${name} from this project?`)) {
                    setNotice(undefined)
                    remove.mutate(member.user_id)
                  }
                }}>Remove</button>}
            </li>
          })}
        </ul>
        {adding && isAdmin && <AddMembersDialog projectId={project.id} members={members.data}
          refresh={refresh} close={(message) => {
            setAdding(false)
            setNotice(message)
            addButton.current?.focus()
          }} />}
      </section>
    </ProjectWorkspace>
  )
}

export function MembersPage() {
  const { projectId } = useParams()
  const query = useProject(projectId)
  if (query.isPending) return <main className="work-panel"><p role="status">Loading project…</p></main>
  if (query.isError || !query.project) return <main className="work-panel">
    <WorkError error={query.error} fallback="Project not found or access has been removed." />
    <Link to="/projects">Back to projects</Link>
  </main>

  return <ProjectMembers key={query.project.id} project={query.project} />
}

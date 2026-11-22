import { useEffect, useRef, useState, type MouseEvent, type SubmitEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ApiError } from '../../api/ApiError'
import { createProject, type Project } from '../../api/projects'
import { ProjectMark } from '../../components/ProjectMark'
import { WorkError } from '../../components/WorkError'
import { useAuth } from '../../auth/useAuth'
import { projectPageQuery, projectPageSize } from './projectQueries'

function projectPath(id: string) {
  return `/issues?project=${encodeURIComponent(id)}`
}

function CreateProjectDialog({ close, onCreated }: { close: () => void; onCreated: (project: Project) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const nameInput = useRef<HTMLInputElement>(null)
  const [validation, setValidation] = useState<{ name?: string; key?: string }>({})
  const mutation = useMutation({
    mutationFn: createProject,
    onSuccess: (project) => {
      dialog.current?.close()
      onCreated(project)
    },
  })
  const duplicate = mutation.error instanceof ApiError && mutation.error.code === 'PROJECT_KEY_TAKEN'

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    nameInput.current?.focus()
  }, [])

  function dismiss() {
    if (mutation.isPending) return
    dialog.current?.close()
    close()
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mutation.isPending) return
    mutation.reset()
    const data = new FormData(event.currentTarget)
    const key = String(data.get('key'))
    const name = String(data.get('name'))
    const errors = {
      name: [...name].length < 1 || [...name].length > 100 ? 'Enter a name with 1–100 characters.' : undefined,
      key: !/^[A-Z]{2,10}$/.test(key) ? 'Enter a key with 2–10 uppercase English letters.' : undefined,
    }
    setValidation(errors)
    if (errors.name || errors.key) {
      event.currentTarget.querySelector<HTMLInputElement>(errors.name ? '[name="name"]' : '[name="key"]')?.focus()
      return
    }
    mutation.mutate({ key, name })
  }

  return (
    <dialog ref={dialog} className="work-dialog" aria-labelledby="create-project-title"
      onCancel={(event) => {
        event.preventDefault()
        dismiss()
      }}
    >
      <div className="work-dialog-heading">
        <h2 id="create-project-title">Create project</h2>
        <button type="button" className="work-dialog-close" aria-label="Close dialog" disabled={mutation.isPending} onClick={dismiss}>×</button>
      </div>
      <form className="work-form" onSubmit={submit} noValidate>
        <div className="work-dialog-body">
          <fieldset disabled={mutation.isPending}>
            <label>
              <span>Project name <span className="work-required" aria-hidden="true">*</span></span>
              <input ref={nameInput} name="name" required placeholder="e.g. Customer Portal"
                aria-invalid={Boolean(validation.name)}
                aria-describedby={validation.name ? 'project-name-error' : undefined} />
            </label>
            <label>
              <span>Project key <span className="work-required" aria-hidden="true">*</span></span>
              <input name="key" required pattern="[A-Z]{2,10}" placeholder="e.g. PORTAL"
                aria-invalid={Boolean(validation.key || duplicate)}
                aria-describedby={`project-key-help${validation.key ? ' project-key-error' : duplicate ? ' project-api-error' : ''}`} />
            </label>
            <p id="project-key-help" className="work-field-help">Use 2–10 uppercase English letters. The key prefixes issue IDs.</p>
          </fieldset>
          {(validation.name || validation.key) && (
            <div role="alert" className="work-error">
              {validation.name && <p id="project-name-error">{validation.name}</p>}
              {validation.key && <p id="project-key-error">{validation.key}</p>}
            </div>
          )}
          {mutation.isError && (
            <div id="project-api-error"><WorkError error={mutation.error} fallback="Unable to create the project." /></div>
          )}
        </div>
        <div className="work-actions work-dialog-actions">
          <button type="button" disabled={mutation.isPending} onClick={dismiss}>Cancel</button>
          <button className="work-primary" disabled={mutation.isPending}>
            {mutation.isPending ? 'Creating…' : 'Create project'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export function ProjectsPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<Project>()
  const createButton = useRef<HTMLButtonElement>(null)
  const dialogTrigger = useRef<HTMLButtonElement>(null)
  const { data, isPending, error, refetch } = useQuery(projectPageQuery(offset))
  const welcomeName = user?.display_name?.trim() || user?.username || 'there'

  function openDialog(event: MouseEvent<HTMLButtonElement>) {
    dialogTrigger.current = event.currentTarget
    setCreating(true)
  }

  function closeDialog() {
    setCreating(false)
    dialogTrigger.current?.focus()
  }

  function onCreated(project: Project) {
    void queryClient.invalidateQueries({ queryKey: ['projects'] })
    setCreated(project)
    setCreating(false)
    createButton.current?.focus()
  }

  return (
    <>
      <section className="work-welcome" aria-label="Welcome">
        <h1>Welcome, {welcomeName}</h1>
        <p>Pick up where you left off and keep your projects moving.</p>
      </section>
      <nav aria-label="Breadcrumb" className="work-breadcrumb"><span>Workspace</span><span aria-hidden="true">/</span><span aria-current="page">Projects</span></nav>
      <div className="work-heading">
        <div>
          <h1>Projects</h1>
          <p className="work-heading-description">Open a project to view and manage its issues.</p>
        </div>
        <button ref={createButton} className="work-primary" type="button" onClick={openDialog}>
          <span aria-hidden="true">＋</span> Create project
        </button>
      </div>
      {created && (
        <p role="status" className="work-success">
          Project created. <Link to={projectPath(created.id)}>{created.name} issues</Link>
        </p>
      )}
      {isPending && <p className="work-panel work-state" role="status">Loading projects…</p>}
      {error && <WorkError error={error} fallback="Unable to load projects." retry={() => void refetch()} />}
      {data && (
        <>
          {data.length === 0 ? (
            <section className="work-panel work-state">
              <h2>No projects found.</h2>
              <button className="work-primary" type="button" onClick={openDialog}>Create your first project</button>
            </section>
          ) : (
            <ul className="work-project-grid" aria-label="Projects">
              {data.slice(0, projectPageSize).map((project) => (
                <li key={project.id}>
                  <Link className="work-project-card" to={projectPath(project.id)} aria-label={project.name}>
                    <div className="work-project-card-heading">
                      <ProjectMark projectKey={project.key} />
                      <div>
                        <h2>{project.name}</h2>
                        <p className="work-key">{project.key}</p>
                      </div>
                    </div>
                    <span className="work-project-card-link">View issues <span aria-hidden="true">→</span></span>
                  </Link>
                  <div className="work-actions">
                    <Link className="work-secondary" to={`/projects/${encodeURIComponent(project.id)}/backlog`} aria-label={`${project.name} backlog`}>Backlog</Link>
                    <Link className="work-secondary" to={`/projects/${encodeURIComponent(project.id)}/board`} aria-label={`${project.name} board`}>Board</Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {(offset > 0 || data.length > projectPageSize) && (
            <nav className="work-pagination" aria-label="Project pages">
              <button type="button" disabled={!offset} onClick={() => setOffset(offset - projectPageSize)}>Previous</button>
              <span>Page {offset / projectPageSize + 1}</span>
              <button type="button" disabled={data.length <= projectPageSize} onClick={() => setOffset(offset + projectPageSize)}>Next</button>
            </nav>
          )}
        </>
      )}
      {creating && <CreateProjectDialog close={closeDialog} onCreated={onCreated} />}
    </>
  )
}

import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { createProject, listProjects, type Project } from '../../api/projects'
import { WorkError } from '../../components/WorkError'

const pageSize = 20

function CreateProjectDialog({ close, onCreated }: { close: () => void; onCreated: (project: Project) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [validation, setValidation] = useState('')
  const mutation = useMutation({ mutationFn: createProject, onSuccess: onCreated })

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mutation.isPending) return
    setValidation('')
    const data = new FormData(event.currentTarget)
    const key = String(data.get('key'))
    const name = String(data.get('name'))
    if (!/^[A-Z]{2,10}$/.test(key) || [...name].length < 1 || [...name].length > 100) {
      mutation.reset()
      setValidation('Enter a key with 2–10 uppercase English letters and a name with 1–100 characters.')
      return
    }
    mutation.mutate({ key, name })
  }

  return (
    <dialog
      ref={dialog}
      className="work-dialog"
      aria-labelledby="create-project-title"
      onCancel={(event) => { event.preventDefault(); if (!mutation.isPending) close() }}
    >
      <h2 id="create-project-title">Create project</h2>
      <form className="work-form" onSubmit={submit} noValidate>
        <fieldset disabled={mutation.isPending}>
          <label>Project name<input name="name" required /></label>
          <label>Project key<input name="key" required pattern="[A-Z]{2,10}" /></label>
          <p className="work-muted">Use 2–10 uppercase English letters.</p>
        </fieldset>
        {validation && <p role="alert" className="work-error">{validation}</p>}
        {mutation.isError && <WorkError error={mutation.error} fallback="Unable to create the project." />}
        <div className="work-actions">
          <button type="button" disabled={mutation.isPending} onClick={close}>Cancel</button>
          <button className="work-primary" disabled={mutation.isPending}>
            {mutation.isPending ? 'Creating…' : 'Create project'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export function ProjectsPage() {
  const queryClient = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<Project>()
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ['projects', offset],
    queryFn: ({ signal }) => listProjects(pageSize + 1, offset, signal),
  })

  function onCreated(project: Project) {
    void queryClient.invalidateQueries({ queryKey: ['projects'] })
    setCreated(project)
    setCreating(false)
  }

  return (
    <>
      <div className="work-heading">
        <h1>Projects</h1>
        <button className="work-primary" type="button" onClick={() => setCreating(true)}>Create project</button>
      </div>
      {created && (
        <p role="status" className="work-success">
          Project created. <Link to={`/issues?project=${created.id}`}>{created.name} issues</Link>
        </p>
      )}
      {isPending && <p role="status">Loading projects…</p>}
      {error && <WorkError error={error} fallback="Unable to load projects." retry={() => void refetch()} />}
      {data && (
        <section className="work-panel">
          {data.length === 0 ? <p>No projects found.</p> : (
            <ul className="work-rows">
              {data.slice(0, pageSize).map((project) => (
                <li key={project.id}>
                  <span className="work-key">{project.key}</span>
                  <Link to={`/issues?project=${project.id}`}>{project.name}</Link>
                </li>
              ))}
            </ul>
          )}
          {(offset > 0 || data.length > pageSize) && (
            <nav className="work-pagination" aria-label="Project pages">
              <button type="button" disabled={!offset} onClick={() => setOffset(offset - pageSize)}>Previous</button>
              <span>Page {offset / pageSize + 1}</span>
              <button type="button" disabled={data.length <= pageSize} onClick={() => setOffset(offset + pageSize)}>Next</button>
            </nav>
          )}
        </section>
      )}
      {creating && <CreateProjectDialog close={() => setCreating(false)} onCreated={onCreated} />}
    </>
  )
}

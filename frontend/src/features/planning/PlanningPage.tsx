import { Link, NavLink, useOutletContext, useSearchParams } from 'react-router-dom'
import type { Project } from '../../api/projects'
import { ProjectMark } from '../../components/ProjectMark'
import { ProjectStatusBoard } from './ProjectStatusBoard'

export function PlanningPage({ view }: { view: 'backlog' | 'board' }) {
  const [params] = useSearchParams()
  const projectId = params.get('project')
  const project = useOutletContext<{ project?: Project } | null>()?.project
  const title = view === 'backlog' ? 'Backlog' : 'Sprint board'

  if (!projectId) {
    return <section className="work-panel work-state">
      <h1>{title}</h1>
      <Link to="/projects">Choose a project</Link>
    </section>
  }

  const scope = new URLSearchParams({ project: projectId })
  return (
    <>
      <nav className="work-breadcrumb" aria-label="Breadcrumb">
        <Link to="/projects">Projects</Link>
        <span aria-hidden="true">/</span>
        <Link to={`/issues?${scope}`}>{project?.name ?? 'Project issues'}</Link>
      </nav>
      <div className="work-heading">
        <div className="work-project-title">
          {project && <ProjectMark projectKey={project.key} />}
          <div>
            {project && <p className="work-key">{project.name}</p>}
            <h1>{title}</h1>
          </div>
        </div>
        <nav className="work-actions" aria-label="Project planning">
          <NavLink className="work-secondary" to={`/backlog?${scope}`}>Backlog</NavLink>
          <NavLink className="work-secondary" to={`/board?${scope}`}>Sprint board</NavLink>
        </nav>
      </div>
      {view === 'backlog' ? (
        <section className="work-panel work-state">
          <h2>Backlog issues unavailable</h2>
          <p>The Issue Service cannot identify issues without a sprint assignment.</p>
        </section>
      ) : (
        <>
          <section className="work-panel work-state">
            <h2>Sprint issues unavailable</h2>
            <p>The Issue Service does not provide sprint assignments.</p>
            <p id="sprint-controls-help">Sprint actions require lifecycle APIs that are currently unavailable.</p>
            <div className="work-actions">
              <button type="button" disabled aria-describedby="sprint-controls-help">Start Sprint</button>
              <button type="button" disabled aria-describedby="sprint-controls-help">Complete Sprint</button>
            </div>
          </section>
          <ProjectStatusBoard key={projectId} projectId={projectId} />
        </>
      )}
    </>
  )
}

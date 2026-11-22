import { createBrowserRouter, Link, Navigate, useSearchParams, type RouteObject } from 'react-router-dom'

import { WorkLayout } from './components/WorkLayout'
import { ProjectsPage } from './features/projects/ProjectsPage'
import { IssueListPage } from './features/issues/IssueListPage'
import { ProjectStatusBoard } from './features/planning/ProjectStatusBoard'
import { BacklogPage } from './features/backlog/BacklogPage'
import { BoardPage } from './features/board/BoardPage'
import { IssueDetailPage } from './features/issues/IssueDetailPage'
import { CreateIssuePage, EditIssuePage } from './features/issues/IssueFormPage'
import './work.css'

import { ProtectedRoute } from './auth/ProtectedRoute'
import { LoginPage } from './features/auth/LoginPage'
import { RegisterPage } from './features/auth/RegisterPage'
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage'
import { ResetPasswordPage } from './features/auth/ResetPasswordPage'

// oxlint-disable-next-line react/only-export-components -- Route elements live with the route table.
function PlanningRoute({ view }: { view: 'backlog' | 'board' }) {
  const [params] = useSearchParams()
  const projectId = params.get('project')
  const title = view === 'backlog' ? 'Backlog' : 'Sprint board'

  if (!projectId) return (
    <section className="work-panel work-state">
      <h1>{title}</h1>
      <Link to="/projects">Choose a project</Link>
    </section>
  )

  const projectPath = `/projects/${encodeURIComponent(projectId)}`
  if (view === 'backlog') return <Navigate to={`${projectPath}/backlog`} replace />

  return (
    <>
      <div className="work-heading">
        <h1>{title}</h1>
        <nav className="work-actions" aria-label="Project planning">
          <Link className="work-secondary" to={`${projectPath}/backlog`}>Backlog</Link>
          <Link className="work-secondary" to={`${projectPath}/board`}>Board by sprint</Link>
        </nav>
      </div>
      <ProjectStatusBoard key={projectId} projectId={projectId} />
    </>
  )
}

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <Navigate to="/projects" replace />,
  },
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/register',
    element: <RegisterPage />,
  },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/projects/:projectId/backlog', element: <BacklogPage /> },
      { path: '/projects/:projectId/board', element: <BoardPage /> },
      {
        element: <WorkLayout />,
        children: [
          { path: '/projects', element: <ProjectsPage /> },
          { path: '/issues', element: <IssueListPage /> },
          { path: '/backlog', element: <PlanningRoute view="backlog" /> },
          { path: '/board', element: <PlanningRoute view="board" /> },
          { path: '/issues/:issueId', element: <IssueDetailPage /> },
          { path: '/projects/:projectId/issues/new', element: <CreateIssuePage /> },
          { path: '/projects/:projectId/issues/:issueId', element: <IssueDetailPage /> },
          { path: '/issues/:issueId/edit', element: <EditIssuePage /> },
        ],
      },
    ],
  },
  {
    path: '*',
    element: <Navigate to="/" replace />,
  },

  {
    path: '/forgot-password',
    element: <ForgotPasswordPage />,
  },

  {
    path: '/reset-password',
    element: <ResetPasswordPage />,
  },
]

export const router = createBrowserRouter(routes)

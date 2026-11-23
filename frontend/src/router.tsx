import { createBrowserRouter, Link, Navigate, useSearchParams, type RouteObject } from 'react-router-dom'

import { WorkLayout } from './components/WorkLayout'
import { MembersPage } from './features/projects/MembersPage'
import { ProjectsPage } from './features/projects/ProjectsPage'
import { IssueListPage } from './features/issues/IssueListPage'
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
import { ProfilePage } from './features/profile/ProfilePage'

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
  return <Navigate to={`${projectPath}/${view}`} replace />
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
      {
        element: <WorkLayout />,
        children: [
          { path: '/profile', element: <ProfilePage /> },
          { path: '/projects', element: <ProjectsPage /> },
          { path: '/issues', element: <IssueListPage /> },
          { path: '/projects/:projectId/backlog', element: <BacklogPage /> },
          { path: '/projects/:projectId/board', element: <BoardPage /> },
          { path: '/projects/:projectId/members', element: <MembersPage /> },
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

import { createBrowserRouter, Navigate, type RouteObject } from 'react-router-dom'

import { WorkLayout } from './components/WorkLayout'
import { ProjectsPage } from './features/projects/ProjectsPage'
import { IssueListPage } from './features/issues/IssueListPage'
import { PlanningPage } from './features/planning/PlanningPage'
import { IssueDetailPage } from './features/issues/IssueDetailPage'
import { CreateIssuePage, EditIssuePage } from './features/issues/IssueFormPage'
import './work.css'

import { ProtectedRoute } from './auth/ProtectedRoute'
import { LoginPage } from './features/auth/LoginPage'
import { RegisterPage } from './features/auth/RegisterPage'
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage'
import { ResetPasswordPage } from './features/auth/ResetPasswordPage'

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
          { path: '/projects', element: <ProjectsPage /> },
          { path: '/issues', element: <IssueListPage /> },
          { path: '/backlog', element: <PlanningPage view="backlog" /> },
          { path: '/board', element: <PlanningPage view="board" /> },
          { path: '/issues/:issueId', element: <IssueDetailPage /> },
          { path: '/projects/:projectId/issues/new', element: <CreateIssuePage /> },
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

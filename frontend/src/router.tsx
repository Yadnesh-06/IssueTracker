import { createBrowserRouter, Navigate } from 'react-router-dom'

import { ProtectedRoute } from './auth/ProtectedRoute'
import { LoginPage } from './features/auth/LoginPage'
import { RegisterPage } from './features/auth/RegisterPage'
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage'
import { ResetPasswordPage } from './features/auth/ResetPasswordPage'
import { BacklogPage } from './features/backlog/BacklogPage'
import { BoardPage } from './features/board/BoardPage'
import { ProjectsPage } from './features/projects/ProjectsPage'
import { IssueDetailPage } from './features/issues/IssueDetailPage'

export const router = createBrowserRouter([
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
        path: '/projects',
        element: <ProjectsPage />,
      },
      {
        path: '/projects/:projectId/issues/:issueId',
        element: <IssueDetailPage />,
      },
      {
        path: '/projects/:projectId/backlog',
        element: <BacklogPage />,
      },
      {
        path: '/projects/:projectId/board',
        element: <BoardPage />,
      },
      {
        path: '/issues/:issueId',
        element: <IssueDetailPage />,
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
])

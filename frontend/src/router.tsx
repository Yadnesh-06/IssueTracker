import { createBrowserRouter, Navigate } from 'react-router-dom'

import { WorkLayout } from './components/WorkLayout'
import { ProjectsPage } from './features/projects/ProjectsPage'
import { IssueListPage } from './features/issues/IssueListPage'
import { IssueDetailPage } from './features/issues/IssueDetailPage'
import './work.css'

import { ProtectedRoute } from './auth/ProtectedRoute'
import { LoginPage } from './features/auth/LoginPage'
import { RegisterPage } from './features/auth/RegisterPage'
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage'
import { ResetPasswordPage } from './features/auth/ResetPasswordPage'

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
        element: <WorkLayout />,
        children: [
          { path: '/projects', element: <ProjectsPage /> },
          { path: '/issues', element: <IssueListPage /> },
          { path: '/issues/:issueId', element: <IssueDetailPage /> },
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
])

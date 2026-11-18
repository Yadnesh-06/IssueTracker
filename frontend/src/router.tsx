
import { createBrowserRouter, Navigate } from 'react-router-dom'

import {
  LoginPlaceholder,
  RegisterPlaceholder,
  ProjectsPlaceholder,
} from './components/PlaceholderPages'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Navigate to="/projects" replace />,
  },
  {
    path: '/login',
    element: <LoginPlaceholder />,
  },
  {
    path: '/register',
    element: <RegisterPlaceholder />,
  },
  {
    path: '/projects',
    element: <ProjectsPlaceholder />,
  },
  {
    path: '*',
    element: <Navigate to="/" replace />,
  },
])

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/useAuth'

import { NotificationBell } from './NotificationBell'


export function LoginPlaceholder() {
  return <h1>Login page coming soon</h1>
}

export function RegisterPlaceholder() {
  return <h1>Registration page coming soon</h1>
}

export function ProjectsPlaceholder() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [isLoggingOut, setIsLoggingOut] = useState(false)

  async function handleLogout() {
    setIsLoggingOut(true)

    try {
      await logout()
    } catch (error) {
      console.error('Logout request failed:', error)
    } finally {
      setIsLoggingOut(false)
      navigate('/login', { replace: true })
    }
  }

  return (
    <main style={{ padding: '2rem' }}>
      <div className="projects-header">
        <h1>Projects page coming soon</h1>
        <NotificationBell />
      </div>


      <p>
        Logged in as: {user?.username}
      </p>

      <button
        type="button"
        onClick={() => void handleLogout()}
        disabled={isLoggingOut}
      >
        {isLoggingOut ? 'Logging out...' : 'Logout'}
      </button>
    </main>
  )
}
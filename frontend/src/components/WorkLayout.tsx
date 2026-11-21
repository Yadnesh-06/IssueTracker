import { useState } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { NotificationBell } from './NotificationBell'

export function WorkLayout() {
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
      navigate('/login', { replace: true })
    }
  }

  return (
    <div className="work-app">
      <header className="work-header">
        <nav aria-label="Workspace">
          <Link to="/projects" className="work-brand">TeamIssueTracker</Link>
          <Link to="/projects">Projects</Link>
          <Link to="/issues">Issues</Link>
        </nav>
        <div className="work-actions">
          <span>{user?.username}</span>
          <NotificationBell />
          <button type="button" disabled={isLoggingOut} onClick={() => void handleLogout()}>
            {isLoggingOut ? 'Logging out…' : 'Logout'}
          </button>
        </div>
      </header>
      <main className="work-main"><Outlet /></main>
    </div>
  )
}

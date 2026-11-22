import {
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { useQueryClient } from '@tanstack/react-query'

import {
  getCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  type LoginCredentials,
  type User,
} from '../api/auth_frontend'

import {
  refreshAccessToken,
  setSessionExpiredHandler,
} from '../api/client'

import { clearAccessToken } from '../api/tokenStore'
import { AuthContext } from './authContextValue'

export function AuthProvider({
  children,
}: {
  children: ReactNode
}) {
  const queryClient = useQueryClient()

  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const clearSession = useCallback(() => {
    clearAccessToken()
    setUser(null)
    queryClient.clear()
  }, [queryClient])

  useEffect(() => {
    setSessionExpiredHandler(clearSession)

    return () => {
      setSessionExpiredHandler(null)
    }
  }, [clearSession])

  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      try {
        await refreshAccessToken()
        const currentUser = await getCurrentUser()

        if (!cancelled) {
          setUser(currentUser)
        }
      } catch {
        if (!cancelled) {
          clearSession()
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false)
        }
      }
    }

    void restoreSession()

    return () => {
      cancelled = true
    }
  }, [clearSession])

  const login = useCallback(
    async (credentials: LoginCredentials) => {
      await loginRequest(credentials)

      try {
        const currentUser = await getCurrentUser()

        queryClient.clear()
        setUser(currentUser)
      } catch (error) {
        clearSession()
        throw error
      }
    },
    [queryClient, clearSession],
  )

  const logout = useCallback(async () => {
    try {
      await logoutRequest()
    } finally {
      clearSession()
    }
  }, [clearSession])

  const updateUser = useCallback((updatedUser: User) => {
    setUser(updatedUser)
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: user !== null,
        isLoading,
        login,
        updateUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

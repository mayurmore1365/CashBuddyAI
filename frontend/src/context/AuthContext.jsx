import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import api, { tokenStore } from '../services/api'

const AuthContext = createContext()

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const refreshUser = useCallback(async () => {
    if (!tokenStore.getAccess()) {
      setUser(null)
      setLoading(false)
      return null
    }
    try {
      const { data } = await api.get('/auth/me')
      setUser(data)
      return data
    } catch {
      tokenStore.clear()
      setUser(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshUser()
    const onExpired = () => {
      setUser(null)
    }
    window.addEventListener('cb:session-expired', onExpired)
    return () => window.removeEventListener('cb:session-expired', onExpired)
  }, [refreshUser])

  const acceptSession = (authData) => {
    tokenStore.set(authData.access_token, authData.refresh_token)
    setUser(authData.user)
  }

  const login = async (email, password, remember_me = true) => {
    const { data } = await api.post('/auth/login', { email, password, remember_me })
    acceptSession(data)
    return data.user
  }

  const logout = async () => {
    try {
      const rt = tokenStore.getRefresh()
      if (rt) await api.post('/auth/logout', { refresh_token: rt })
    } catch {
      // ignore network error on logout
    } finally {
      tokenStore.clear()
      setUser(null)
    }
  }

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout, acceptSession, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}

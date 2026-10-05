import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { auth as authApi } from '../api/endpoints'
import { getToken, setToken, setUnauthorizedHandler } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const signOut = useCallback(() => {
    setToken(null)
    setUser(null)
  }, [])

  // An expired or revoked token signs the user out everywhere at once.
  useEffect(() => {
    setUnauthorizedHandler(signOut)
    return () => setUnauthorizedHandler(null)
  }, [signOut])

  // Restore the session on first load.
  useEffect(() => {
    let cancelled = false

    async function restore() {
      if (!getToken()) {
        setLoading(false)
        return
      }
      try {
        const profile = await authApi.me()
        if (!cancelled) setUser(profile)
      } catch (error) {
        // Only a rejected token ends the session; a backend that is briefly down should not.
        if (!cancelled && error?.response?.status === 401) setToken(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    restore()
    return () => {
      cancelled = true
    }
  }, [])

  const signIn = useCallback(async (email, password) => {
    const data = await authApi.login(email, password)
    setToken(data.access_token)
    setUser(data.user)
    return data.user
  }, [])

  const register = useCallback(async (payload) => {
    const data = await authApi.register(payload)
    setToken(data.access_token)
    setUser(data.user)
    return data.user
  }, [])

  const updateProfile = useCallback(async (payload) => {
    const updated = await authApi.updateProfile(payload)
    setUser(updated)
    return updated
  }, [])

  // The server revokes every older token on a password change and returns a new one.
  const changePassword = useCallback(async (currentPassword, newPassword) => {
    const data = await authApi.changePassword(currentPassword, newPassword)
    setToken(data.access_token)
    setUser(data.user)
    return data.user
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      isAuthenticated: Boolean(user),
      signIn,
      register,
      signOut,
      updateProfile,
      changePassword,
    }),
    [user, loading, signIn, register, signOut, updateProfile, changePassword],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>')
  return context
}

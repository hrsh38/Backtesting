import { createContext, useContext, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { clearToken, getToken, login as apiLogin, setToken } from '../api/client'

const AuthContext = createContext(null)
export const useAuth = () => useContext(AuthContext)

export function AuthProvider({ children }) {
  const [token, setTok] = useState(getToken())
  const navigate = useNavigate()

  useEffect(() => {
    const onUnauthorized = () => {
      clearToken()
      setTok(null)
      navigate('/login')
    }
    window.addEventListener('auth:unauthorized', onUnauthorized)
    return () => window.removeEventListener('auth:unauthorized', onUnauthorized)
  }, [navigate])

  const login = async (username, password) => {
    const { data } = await apiLogin(username, password)
    setToken(data.access_token)
    setTok(data.access_token)
  }

  const logout = () => {
    clearToken()
    setTok(null)
    navigate('/login')
  }

  return (
    <AuthContext.Provider value={{ token, isAuthed: !!token, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

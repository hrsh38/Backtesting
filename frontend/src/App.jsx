import { Routes, Route } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import LoginPage from './pages/LoginPage'
import HistoryPage from './pages/HistoryPage'
import NewBacktestPage from './pages/NewBacktestPage'
import RunDetailPage from './pages/RunDetailPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <HistoryPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/backtests/new"
        element={
          <ProtectedRoute>
            <NewBacktestPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/backtests/:id"
        element={
          <ProtectedRoute>
            <RunDetailPage />
          </ProtectedRoute>
        }
      />
    </Routes>
  )
}

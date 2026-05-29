import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listRuns, errMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import RunCard from '../components/RunCard'
import ThemeToggle from '../components/ThemeToggle'

export default function HistoryPage() {
  const { logout } = useAuth()
  const [runs, setRuns] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    listRuns()
      .then(({ data }) => setRuns(data))
      .catch((e) => setError(errMessage(e)))
  }, [])

  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Backtests</h1>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          <button
            onClick={logout}
            className="text-sm text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100"
          >
            Sign out
          </button>
          <Link
            to="/backtests/new"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700"
          >
            New backtest
          </Link>
        </div>
      </header>

      {error && <p className="mt-6 text-sm text-red-600 dark:text-red-400">{error}</p>}

      {runs === null && !error && (
        <div className="mt-6 space-y-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      )}

      {runs && runs.length === 0 && (
        <div className="mt-16 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-slate-200 text-2xl dark:bg-slate-800">
            📈
          </div>
          <p className="text-slate-600 dark:text-slate-400">No backtests yet.</p>
          <Link
            to="/backtests/new"
            className="mt-3 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700"
          >
            Create your first one
          </Link>
        </div>
      )}

      {runs && runs.length > 0 && (
        <div className="mt-6 space-y-3">
          {runs.map((r) => (
            <RunCard key={r.id} run={r} />
          ))}
        </div>
      )}
    </div>
  )
}

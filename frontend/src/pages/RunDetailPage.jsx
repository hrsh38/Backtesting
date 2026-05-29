import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useBacktest } from '../hooks/useBacktest'
import ChatThread from '../components/ChatThread'
import EquityCurve from '../components/EquityCurve'
import MetricsTable from '../components/MetricsTable'
import TradeLog from '../components/TradeLog'
import StatusBadge from '../components/StatusBadge'
import ThemeToggle from '../components/ThemeToggle'

const LIVE = ['pending', 'awaiting_confirmation', 'running']

function ResultsPanel({ run }) {
  if (run.status === 'failed') {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-900 dark:bg-red-950/40">
        <p className="font-medium text-red-800 dark:text-red-300">Backtest failed</p>
        <p className="mt-1 break-words text-sm text-red-700 dark:text-red-400">
          {run.error_message || 'Unknown error.'}
        </p>
      </div>
    )
  }

  if (LIVE.includes(run.status)) {
    const msg =
      run.status === 'running'
        ? 'Running backtest… fetching data, executing strategy, computing metrics.'
        : 'Waiting to start…'
    return (
      <div className="space-y-3">
        <div className="flex items-center gap-3 rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-900 dark:bg-blue-950/40">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-blue-300 border-t-blue-600" />
          <span className="text-sm text-blue-800 dark:text-blue-300">{msg}</span>
        </div>
        <div className="h-72 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-16 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      </div>
    )
  }

  if (run.status === 'done' && run.result) {
    return (
      <div className="space-y-6">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 text-sm font-medium text-slate-700 dark:text-slate-300">Equity curve</h3>
          <EquityCurve equityCurve={run.result.equity_curve} />
        </div>
        <MetricsTable metrics={run.result.metrics} />
        <div>
          <h3 className="mb-2 text-sm font-medium text-slate-700 dark:text-slate-300">Trades</h3>
          <TradeLog trades={run.result.trades} />
        </div>
      </div>
    )
  }

  return <div className="text-sm text-slate-500 dark:text-slate-400">No results yet.</div>
}

export default function RunDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { run, loading, error } = useBacktest(id)
  const [showParams, setShowParams] = useState(false)

  if (loading && !run) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-6">
        <div className="h-8 w-1/2 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
        <div className="mt-6 h-96 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-6">
        <Link to="/" className="text-sm text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100">← Backtests</Link>
        <p className="mt-4 text-red-600 dark:text-red-400">{error}</p>
      </div>
    )
  }

  if (!run) return null

  const params = run.params || {}

  const refine = () => {
    const seed =
      `Refine this strategy: ${run.summary || ''}. ` +
      `Entry: ${params.entry_logic || '—'}. Exit: ${params.exit_logic || '—'}. ` +
      `What would you like to change?`
    navigate('/backtests/new', {
      state: {
        seed,
        parentId: run.id,
        context: {
          instrument: params.instrument,
          resolution: params.resolution,
          session: params.session,
          start_date: params.start_date,
          end_date: params.end_date,
        },
      },
    })
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/" className="text-sm text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100">← Backtests</Link>
          <h1 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            {run.summary || 'Backtest'}
          </h1>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={run.status} />
          <ThemeToggle />
        </div>
      </header>

      {run.parent_run_id && (
        <Link
          to={`/backtests/${run.parent_run_id}`}
          className="mt-2 inline-block text-xs text-slate-500 hover:text-brand-700 dark:text-slate-400"
        >
          ↑ Refined from a previous backtest
        </Link>
      )}

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        {/* Conversation + params */}
        <section className="space-y-4">
          <h2 className="text-sm font-medium text-slate-700 dark:text-slate-300">Conversation</h2>
          <ChatThread messages={run.conversation || []} />

          {run.params && (
            <div className="rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
              <button
                onClick={() => setShowParams((s) => !s)}
                className="flex w-full items-center justify-between px-4 py-2.5 text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Parameters
                <span className="text-slate-400 dark:text-slate-500">{showParams ? '▲' : '▼'}</span>
              </button>
              {showParams && (
                <pre className="overflow-x-auto border-t border-slate-100 px-4 py-3 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
                  {JSON.stringify(params, null, 2)}
                </pre>
              )}
            </div>
          )}

          <button
            onClick={refine}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:border-brand-500 hover:text-brand-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-brand-500"
          >
            Refine this strategy
          </button>
        </section>

        {/* Results */}
        <section>
          <ResultsPanel run={run} />
        </section>
      </div>
    </div>
  )
}

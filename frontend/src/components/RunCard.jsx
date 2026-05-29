import { Link } from 'react-router-dom'
import StatusBadge from './StatusBadge'
import { fmtPct, fmtNum, relativeTime, signColor } from '../utils/format'

function Badge({ children }) {
  return (
    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
      {children}
    </span>
  )
}

export default function RunCard({ run }) {
  const p = run.params || {}
  const m = run.metrics_preview || {}
  const done = run.status === 'done'

  return (
    <Link
      to={`/backtests/${run.id}`}
      className="block rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-brand-500 hover:shadow dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500"
    >
      <div className="flex items-start justify-between gap-3">
        <p className="font-medium text-slate-900 dark:text-slate-100">
          {run.summary || 'Untitled backtest'}
        </p>
        <StatusBadge status={run.status} />
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        {p.instrument && <Badge>{p.instrument}</Badge>}
        {p.resolution && <Badge>{p.resolution}</Badge>}
        {p.session && <Badge>{p.session}</Badge>}
        {p.start_date && p.end_date && <Badge>{p.start_date} → {p.end_date}</Badge>}
      </div>

      {done && (
        <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-sm dark:border-slate-800">
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">Return</div>
            <div className={`font-semibold ${signColor(m.total_return_pct)}`}>
              {fmtPct(m.total_return_pct)}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">Sharpe</div>
            <div className="font-semibold text-slate-900 dark:text-slate-100">{fmtNum(m.sharpe_ratio)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500 dark:text-slate-400">Win rate</div>
            <div className="font-semibold text-slate-900 dark:text-slate-100">{fmtNum(m.win_rate_pct, 1)}%</div>
          </div>
        </div>
      )}

      <div className="mt-3 text-xs text-slate-400 dark:text-slate-500">{relativeTime(run.created_at)}</div>
    </Link>
  )
}

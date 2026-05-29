import { fmtPct, fmtNum, signColor } from '../utils/format'

export default function MetricsTable({ metrics }) {
  if (!metrics) return null

  const cells = [
    { label: 'Total return', value: fmtPct(metrics.total_return_pct), color: signColor(metrics.total_return_pct) },
    { label: 'Annualized', value: fmtPct(metrics.annualized_return_pct), color: signColor(metrics.annualized_return_pct) },
    { label: 'Sharpe', value: fmtNum(metrics.sharpe_ratio), color: signColor(metrics.sharpe_ratio) },
    { label: 'Max drawdown', value: fmtPct(metrics.max_drawdown_pct), color: 'text-red-600' },
    { label: 'Win rate', value: `${fmtNum(metrics.win_rate_pct, 1)}%` },
    { label: 'Profit factor', value: fmtNum(metrics.profit_factor) },
    { label: 'Total trades', value: metrics.total_trades ?? '—' },
    { label: 'Avg duration', value: `${fmtNum(metrics.avg_trade_duration_min, 0)} min` },
  ]

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {cells.map((c) => (
        <div key={c.label} className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs text-slate-500 dark:text-slate-400">{c.label}</div>
          <div className={`mt-1 text-lg font-semibold ${c.color || 'text-slate-900 dark:text-slate-100'}`}>
            {c.value}
          </div>
        </div>
      ))}
    </div>
  )
}

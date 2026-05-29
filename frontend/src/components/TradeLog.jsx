import { useState } from 'react'
import { fmtDateTime, fmtNum, fmtUsd, signColor } from '../utils/format'

const PAGE_SIZE = 20

export default function TradeLog({ trades }) {
  const [page, setPage] = useState(0)

  if (!trades || trades.length === 0) {
    return <div className="text-sm text-slate-500 dark:text-slate-400">No trades were taken.</div>
  }

  const pages = Math.ceil(trades.length / PAGE_SIZE)
  const slice = trades.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE)

  return (
    <div>
      <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
        <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th className="px-3 py-2">Entry</th>
              <th className="px-3 py-2">Exit</th>
              <th className="px-3 py-2">Dir</th>
              <th className="px-3 py-2 text-right">Entry $</th>
              <th className="px-3 py-2 text-right">Exit $</th>
              <th className="px-3 py-2 text-right">P&amp;L</th>
              <th className="px-3 py-2 text-right">Dur (min)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white text-slate-800 dark:divide-slate-800 dark:bg-slate-900 dark:text-slate-200">
            {slice.map((t, i) => (
              <tr key={i}>
                <td className="whitespace-nowrap px-3 py-2 text-slate-600 dark:text-slate-400">{fmtDateTime(t.entry_time)}</td>
                <td className="whitespace-nowrap px-3 py-2 text-slate-600 dark:text-slate-400">{fmtDateTime(t.exit_time)}</td>
                <td className="px-3 py-2 capitalize">{t.direction}</td>
                <td className="px-3 py-2 text-right">{fmtNum(t.entry_price)}</td>
                <td className="px-3 py-2 text-right">{fmtNum(t.exit_price)}</td>
                <td className={`px-3 py-2 text-right font-medium ${signColor(t.pnl)}`}>{fmtUsd(t.pnl)}</td>
                <td className="px-3 py-2 text-right text-slate-600 dark:text-slate-400">{fmtNum(t.duration_min, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {pages > 1 && (
        <div className="mt-3 flex items-center justify-between text-sm">
          <span className="text-slate-500 dark:text-slate-400">
            Page {page + 1} of {pages} · {trades.length} trades
          </span>
          <div className="flex gap-2">
            <button
              className="rounded border border-slate-300 px-3 py-1 text-slate-700 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              disabled={page === 0}
            >
              Prev
            </button>
            <button
              className="rounded border border-slate-300 px-3 py-1 text-slate-700 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              onClick={() => setPage((p) => Math.min(pages - 1, p + 1))}
              disabled={page >= pages - 1}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts'
import { fmtDateTime, fmtUsd } from '../utils/format'
import { useTheme } from '../theme/ThemeContext'

export default function EquityCurve({ equityCurve }) {
  const { theme } = useTheme()
  const dark = theme === 'dark'
  const gridStroke = dark ? '#334155' : '#e2e8f0'
  const tickFill = dark ? '#94a3b8' : '#64748b'

  if (!equityCurve || equityCurve.length === 0) {
    return <div className="text-sm text-slate-500 dark:text-slate-400">No equity data.</div>
  }

  // equityCurve: [[isoTimestamp, value], ...]
  const peak = []
  let running = -Infinity
  const data = equityCurve.map(([t, v]) => {
    running = Math.max(running, v)
    const dd = running > 0 ? (v / running - 1) * 100 : 0
    peak.push(dd)
    return { t, value: v, dd }
  })

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
          <XAxis
            dataKey="t"
            tickFormatter={fmtDateTime}
            tick={{ fontSize: 11, fill: tickFill }}
            minTickGap={48}
          />
          <YAxis
            domain={['auto', 'auto']}
            tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
            tick={{ fontSize: 11, fill: tickFill }}
            width={56}
          />
          <Tooltip
            formatter={(value, name) =>
              name === 'value' ? [fmtUsd(value), 'Equity'] : [`${value.toFixed(2)}%`, 'Drawdown']
            }
            labelFormatter={fmtDateTime}
            contentStyle={{
              fontSize: 12,
              borderRadius: 8,
              backgroundColor: dark ? '#1e293b' : '#ffffff',
              border: `1px solid ${dark ? '#334155' : '#e2e8f0'}`,
              color: dark ? '#e2e8f0' : '#0f172a',
            }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#2563eb"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

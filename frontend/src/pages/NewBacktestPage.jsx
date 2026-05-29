import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useChat } from '../hooks/useChat'
import { runBacktest, errMessage } from '../api/client'
import ChatThread from '../components/ChatThread'
import ThemeToggle from '../components/ThemeToggle'

const PLACEHOLDER =
  "Describe your strategy logic. e.g. \"Long when RSI(14) < 30, exit when RSI > 55. Take your best guess on stops.\""

const INSTRUMENTS = ['NQ', 'ES']
const RESOLUTIONS = ['1min', '5min', '15min', '30min', '1hour']
const SESSIONS = [
  { value: 'RTH', label: 'RTH (regular hours)' },
  { value: 'ETH', label: 'ETH (extended hours)' },
]

const SELECT_CLS =
  'w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 ' +
  'focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 disabled:opacity-60 ' +
  'dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100'

function Field({ label, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-slate-500 dark:text-slate-400">
        {label}
      </span>
      {children}
    </label>
  )
}

export default function NewBacktestPage() {
  const navigate = useNavigate()
  const location = useLocation()
  // A "Refine this strategy" navigation can seed the first message and link the
  // new run to its parent.
  const { runId, messages, ready, summary, sending, error, send } = useChat(
    location.state?.parentId,
  )
  const [input, setInput] = useState(location.state?.seed || '')
  const [launching, setLaunching] = useState(false)
  const [launchError, setLaunchError] = useState(null)
  const endRef = useRef(null)

  // Fixed context the user picks up front; locked once the conversation starts.
  // A "Refine" navigation pre-fills these from the parent run.
  const seeded = location.state?.context || {}
  const [instrument, setInstrument] = useState(seeded.instrument || 'NQ')
  const [resolution, setResolution] = useState(seeded.resolution || '15min')
  const [session, setSession] = useState(seeded.session || 'RTH')
  const [startDate, setStartDate] = useState(seeded.start_date || '2024-01-02')
  const [endDate, setEndDate] = useState(seeded.end_date || '2024-01-31')
  const locked = messages.length > 0

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const onSend = async (e) => {
    e.preventDefault()
    const text = input
    setInput('')
    await send(text, {
      instrument,
      resolution,
      session,
      start_date: startDate,
      end_date: endDate,
    })
  }

  const onRun = async () => {
    if (!runId) return
    setLaunching(true)
    setLaunchError(null)
    try {
      await runBacktest(runId)
      navigate(`/backtests/${runId}`)
    } catch (err) {
      setLaunchError(errMessage(err))
      setLaunching(false)
    }
  }

  return (
    <div className="mx-auto flex h-full max-w-2xl flex-col px-4">
      <header className="flex items-center gap-3 py-3">
        <Link
          to="/"
          className="text-sm text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100"
        >
          ← Backtests
        </Link>
        <h1 className="font-semibold text-slate-900 dark:text-slate-100">New backtest</h1>
        <div className="ml-auto">
          <ThemeToggle />
        </div>
      </header>

      <div className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Field label="Instrument">
            <select
              className={SELECT_CLS}
              value={instrument}
              disabled={locked}
              onChange={(e) => setInstrument(e.target.value)}
            >
              {INSTRUMENTS.map((i) => (
                <option key={i} value={i}>{i}</option>
              ))}
            </select>
          </Field>
          <Field label="Timeframe">
            <select
              className={SELECT_CLS}
              value={resolution}
              disabled={locked}
              onChange={(e) => setResolution(e.target.value)}
            >
              {RESOLUTIONS.map((r) => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
          </Field>
          <Field label="Session">
            <select
              className={SELECT_CLS}
              value={session}
              disabled={locked}
              onChange={(e) => setSession(e.target.value)}
            >
              {SESSIONS.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </Field>
          <Field label="Start date">
            <input
              type="date"
              className={SELECT_CLS}
              value={startDate}
              disabled={locked}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </Field>
          <Field label="End date">
            <input
              type="date"
              className={SELECT_CLS}
              value={endDate}
              disabled={locked}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </Field>
        </div>
        {locked && (
          <p className="mt-2 text-xs text-slate-400 dark:text-slate-500">
            Locked for this backtest — start a new one to change these.
          </p>
        )}
      </div>

      <div className="flex-1 overflow-y-auto py-4">
        {messages.length === 0 && (
          <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-white/50 p-6 text-center text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-400">
            Pick your instrument, timeframe, and dates above, then describe the strategy logic.
          </div>
        )}
        <ChatThread messages={messages} thinking={sending} />
        {error && <p className="mt-3 text-sm text-red-600 dark:text-red-400">{error}</p>}

        {ready && (
          <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 dark:border-emerald-800 dark:bg-emerald-900/30">
            <p className="text-sm font-medium text-emerald-900 dark:text-emerald-200">
              {summary || 'Strategy ready.'}
            </p>
            <button
              onClick={onRun}
              disabled={launching}
              className="mt-3 w-full rounded-lg bg-emerald-600 py-2.5 font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {launching ? 'Starting…' : 'Run backtest'}
            </button>
            {launchError && (
              <p className="mt-2 text-sm text-red-600 dark:text-red-400">{launchError}</p>
            )}
            <p className="mt-2 text-center text-xs text-emerald-700 dark:text-emerald-400">
              or keep typing below to refine it
            </p>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={onSend}
        className="sticky bottom-0 flex gap-2 bg-slate-100 py-3 dark:bg-slate-950"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={PLACEHOLDER}
          disabled={sending}
          className="flex-1 rounded-full border border-slate-300 px-4 py-2.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-500"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="rounded-full bg-brand-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </div>
  )
}

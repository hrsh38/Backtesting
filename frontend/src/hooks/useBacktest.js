import { useEffect, useRef, useState } from 'react'
import { getRun, errMessage } from '../api/client'

const LIVE = ['pending', 'awaiting_confirmation', 'running']

// Fetches a run and polls every 3s while it's still in a live (non-terminal)
// state. Returns the full run (conversation, params, result).
export function useBacktest(id, intervalMs = 3000) {
  const [run, setRun] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const timer = useRef(null)

  useEffect(() => {
    let active = true

    const poll = async () => {
      try {
        const { data } = await getRun(id)
        if (!active) return
        setRun(data)
        setLoading(false)
        if (LIVE.includes(data.status)) {
          timer.current = setTimeout(poll, intervalMs)
        }
      } catch (e) {
        if (!active) return
        setError(errMessage(e))
        setLoading(false)
      }
    }

    setLoading(true)
    poll()
    return () => {
      active = false
      if (timer.current) clearTimeout(timer.current)
    }
  }, [id, intervalMs])

  return { run, loading, error, setRun }
}

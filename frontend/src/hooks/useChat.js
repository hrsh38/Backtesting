import { useState } from 'react'
import { createRun, sendChat, errMessage } from '../api/client'

// Manages a New Backtest conversation. The run is created lazily on the first
// message so navigating away without sending leaves no empty rows. An optional
// parentRunId links a "refine this strategy" child to its parent.
export function useChat(parentRunId = null) {
  const [runId, setRunId] = useState(null)
  const [messages, setMessages] = useState([])
  const [ready, setReady] = useState(false)
  const [params, setParams] = useState(null)
  const [summary, setSummary] = useState(null)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)

  const send = async (text, context) => {
    const trimmed = text.trim()
    if (!trimmed || sending) return
    setSending(true)
    setError(null)
    setMessages((m) => [...m, { role: 'user', content: trimmed }])
    try {
      let id = runId
      if (!id) {
        const { data } = await createRun(parentRunId)
        id = data.id
        setRunId(id)
      }
      const { data } = await sendChat(id, trimmed, context)
      setMessages((m) => [...m, { role: 'assistant', content: data.reply }])
      setReady(Boolean(data.ready))
      setParams(data.params || null)
      setSummary(data.summary || null)
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setSending(false)
    }
  }

  return { runId, messages, ready, params, summary, sending, error, send }
}

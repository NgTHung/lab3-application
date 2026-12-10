import { useCallback, useEffect, useRef, useState } from 'react'
import { applyHistoryChange, readLegacyHistory, type HistoryChange } from './chatHistory'
import { syncStoredHistory } from './chatHistoryStorage'

export function useChatHistory() {
  const [history, setHistory] = useState(readLegacyHistory)
  const [historyReady, setHistoryReady] = useState(false)
  const [historyError, setHistoryError] = useState(false)
  const [evictedChats, setEvictedChats] = useState(0)
  const pending = useRef<HistoryChange[]>([])
  const queue = useRef(Promise.resolve())
  const channel = useRef<BroadcastChannel | null>(null)

  const sync = useCallback((write = false) => {
    queue.current = queue.current.then(async () => {
      const changes = write ? pending.current.slice() : []
      try {
        const stored = await syncStoredHistory(changes)
        pending.current.splice(0, changes.length)
        setHistory(pending.current.reduce(applyHistoryChange, stored.history))
        if (!pending.current.length) setHistoryError(false)
        if (stored.evicted) setEvictedChats((count) => count + stored.evicted)
        if (changes.length) channel.current?.postMessage(stored.evicted)
      } catch {
        setHistoryError(true)
      } finally {
        setHistoryReady(true)
      }
    })
  }, [])

  useEffect(() => {
    const updates = typeof BroadcastChannel === 'function' ? new BroadcastChannel('sotay-qa.history') : null
    channel.current = updates
    const refresh = () => sync()
    function onMessage(event: MessageEvent<number>) {
      if (event.data > 0) setEvictedChats((count) => count + event.data)
      refresh()
    }
    updates?.addEventListener('message', onMessage)
    window.addEventListener('focus', refresh)
    refresh()
    return () => {
      window.removeEventListener('focus', refresh)
      channel.current = null
      updates?.close()
    }
  }, [sync])

  function changeHistory(change: HistoryChange) {
    pending.current.push(change)
    setHistory((current) => applyHistoryChange(current, change))
    sync(true)
  }

  return { history, historyReady, historyError, evictedChats, changeHistory, retryHistory: () => sync(true) }
}

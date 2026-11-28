// Plumbing demo only: proves the typed client, streaming and citations work end to end.
// The frontend owner replaces this UI; keep using the generated client + askStream().
import { useMutation, useQuery } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import type { AskRequest, AskResponse, RetrievedNode } from './client'
import { askMutation, healthOptions } from './client/@tanstack/react-query.gen'
import { askStream } from './lib/askStream'

type Mode = NonNullable<AskRequest['mode']>

export default function App() {
  const health = useQuery({ ...healthOptions(), refetchInterval: 10_000 })
  const ask = useMutation(askMutation())

  const [question, setQuestion] = useState('Điều kiện để được hoãn thi là gì?')
  const [mode, setMode] = useState<Mode>('raptor')
  const [streamText, setStreamText] = useState('')
  const [streamSources, setStreamSources] = useState<RetrievedNode[]>([])
  const [streamResult, setStreamResult] = useState<AskResponse | null>(null)
  const [streamError, setStreamError] = useState<string | null>(null)
  const [streaming, setStreaming] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  async function runStream() {
    abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    setStreamText('')
    setStreamSources([])
    setStreamResult(null)
    setStreamError(null)
    setStreaming(true)
    try {
      for await (const ev of askStream({ question, mode }, ctrl.signal)) {
        if (ev.event === 'retrieved') setStreamSources(ev.data)
        else if (ev.event === 'token') setStreamText((t) => t + ev.data.t)
        else if (ev.event === 'done') setStreamResult(ev.data)
        else if (ev.event === 'error') setStreamError(ev.data.detail)
      }
    } catch (e) {
      if (!ctrl.signal.aborted) setStreamError(String(e))
    } finally {
      setStreaming(false)
    }
  }

  const result = streamResult ?? ask.data
  const sources = result?.retrieved ?? streamSources

  return (
    <main>
      <h1>Sổ tay Sinh viên Q&amp;A</h1>
      <p className="muted">
        Backend:{' '}
        {health.isError
          ? 'offline'
          : health.data
            ? `${health.data.status} · ${health.data.mock ? 'MOCK' : health.data.model} · index ${health.data.index_version ?? 'missing'}`
            : '…'}
      </p>

      <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={3} />
      <div className="row">
        <select value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
          <option value="raptor">raptor</option>
          <option value="flat">flat</option>
          <option value="bm25">bm25</option>
          <option value="hybrid">hybrid</option>
        </select>
        <button onClick={() => ask.mutate({ body: { question, mode } })} disabled={ask.isPending}>
          Hỏi
        </button>
        <button onClick={runStream} disabled={streaming}>
          Hỏi (stream)
        </button>
        <span className="muted">Try “!refuse” or “!error” in mock mode.</span>
      </div>

      {ask.isError && <p className="error">{JSON.stringify(ask.error)}</p>}
      {streamError && <p className="error">{streamError}</p>}

      <section>
        <h2>Answer {result?.refused && <span className="badge">not in handbook</span>}</h2>
        <p className="answer">{streamResult || !streamText ? (result?.answer ?? (ask.isPending ? '…' : '')) : streamText}</p>
        {result && (
          <p className="muted">
            {result.meta.mode} · {result.meta.model} · {result.meta.latency_ms} ms · {result.meta.context_tokens}/
            {result.meta.budget_tokens} tokens
          </p>
        )}
      </section>

      {result && result.citations.length > 0 && (
        <section>
          <h2>Citations</h2>
          <ul>
            {result.citations.map((c) => (
              <li key={c.node_id}>
                <a href={`/static/sotay.pdf#page=${c.pdf_page}`} target="_blank" rel="noreferrer">
                  tr. {c.page}
                </a>{' '}
                — {c.section}
              </li>
            ))}
          </ul>
        </section>
      )}

      {sources.length > 0 && (
        <section>
          <h2>Retrieved nodes</h2>
          {sources.map((n) => (
            <details key={n.node_id}>
              <summary>
                <span className="badge">{n.layer === 0 ? 'leaf' : `summary L${n.layer}`}</span> {n.score.toFixed(3)} ·{' '}
                {n.section} · tr. {n.pages.join(', ')}
              </summary>
              <pre>{n.text}</pre>
            </details>
          ))}
        </section>
      )}
    </main>
  )
}

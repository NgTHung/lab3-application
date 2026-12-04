// Typed reader for POST /api/ask/stream (server-sent events over fetch).
// EventSource cannot POST, so the stream is parsed by hand here.
// Event order: retrieved -> token* -> done, or error at any point.
import type { AskRequest, AskResponse, RetrievedNode } from '../client'

export type AskStreamEvent =
  | { event: 'retrieved'; data: RetrievedNode[] }
  | { event: 'token'; data: { t: string } }
  | { event: 'done'; data: AskResponse }
  | { event: 'error'; data: { detail: string } }

export async function* askStream(body: AskRequest, signal?: AbortSignal): AsyncGenerator<AskStreamEvent> {
  const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
  const res = await fetch(`${baseUrl}/api/ask/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok || !res.body) {
    // 501 / 503 / 422 come back as normal JSON errors before the stream starts.
    const detail = await res.json().then((j) => JSON.stringify(j.detail ?? j)).catch(() => res.statusText)
    yield { event: 'error', data: { detail: `${res.status}: ${detail}` } }
    return
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      buffer = buffer.replace(/\r\n/g, '\n')
      let sep: number
      while ((sep = buffer.indexOf('\n\n')) >= 0) {
        const raw = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        let event = 'message'
        const data: string[] = []
        for (const line of raw.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim()
          else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
        }
        if (data.length && ['retrieved', 'token', 'done', 'error'].includes(event)) {
          yield { event, data: JSON.parse(data.join('\n')) } as AskStreamEvent
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

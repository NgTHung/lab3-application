import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { ask, feedback, type AskResponse } from './client'
import { AnswerText } from './Answer'
import { Dialog, pdfLink, SourceTree } from './Sources'
import { retrievalModes, type RetrievalMode } from './lib/retrievalModes'

const modeCount = retrievalModes.length
const seconds = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 })
const errorMessages: Partial<Record<number, string>> = {
  501: 'Máy chủ chưa hỗ trợ chế độ tìm này.',
  502: 'Máy chủ gặp lỗi khi tạo câu trả lời.',
  503: 'Dữ liệu sổ tay chưa sẵn sàng trên máy chủ.',
  504: 'Máy chủ mất quá nhiều thời gian để trả lời.',
}
type ComparisonResult = { ok: true; result: AskResponse } | { ok: false; status?: number }
type VoteChoice = RetrievalMode | 'tie'

function formatTime({ processing_ms, latency_ms }: AskResponse['meta']) {
  if (processing_ms == null) return `${seconds.format(latency_ms / 1000)} giây tổng (gồm thời gian chờ)`
  return `${seconds.format(processing_ms / 1000)} giây xử lý (trừ thời gian chờ LLM)`
}

export default function Compare({ initialQuestion }: { initialQuestion: string }) {
  const [input, setInput] = useState(initialQuestion)
  const [results, setResults] = useState<Partial<Record<RetrievalMode, ComparisonResult>>>({})
  const [selected, setSelected] = useState<{ result: AskResponse; id: string } | null>(null)
  const [tree, setTree] = useState<string | null>(null)
  const comparison = useMutation({
    mutationFn: (question: string) => Promise.all(retrievalModes.map(async ({ mode }) => {
      const { data, response } = await ask({ body: { question, mode } })
      const outcome: ComparisonResult = data ? { ok: true, result: data } : { ok: false, status: response?.status }
      setResults((current) => ({ ...current, [mode]: outcome }))
    })),
  })
  const candidates = retrievalModes.flatMap(({ mode, label }) => {
    const outcome = results[mode]
    return outcome?.ok ? [{ mode, label, result: outcome.result }] : []
  })
  const vote = useMutation({
    mutationFn: async (choice: VoteChoice) => {
      const question = comparison.variables
      const chosen = choice === 'tie' ? candidates : candidates.filter(({ mode }) => mode === choice)
      if (!question || chosen.length < (choice === 'tie' ? 2 : 1)) throw new Error('Chưa có kết quả')
      const answer = choice === 'tie'
        ? chosen.map(({ mode, result }) => `[${mode}]\n${result.answer}`).join('\n\n')
        : chosen[0].result.answer
      return feedback({ body: { question, answer, rating: 1, comment: `compare:${choice}`,
        meta: choice === 'tie' ? null : chosen[0].result.meta }, throwOnError: true })
    },
  })

  const canVote = !comparison.isPending && candidates.length > 0
  const votes: { mode: VoteChoice; label: string }[] = candidates.map(({ mode, label }) => ({ mode, label }))
  if (candidates.length > 1) votes.push({ mode: 'tie', label: 'Ngang nhau' })
  const selection = selected?.result.retrieved.find((node) => node.node_id === selected.id)
  return <main className="main">
    <div className="scroll"><div className="column compare-page">
      <h1>So sánh chế độ tìm</h1>
      <p className="visually-hidden" role="status">{comparison.isPending ? `Đang so sánh ${modeCount} chế độ tìm.` : ''}</p>
      {comparison.variables && <>
        <div className="question-bubble">{comparison.variables}</div>
        <div className="comparison-grid">{retrievalModes.map(({ mode, label }) => {
          const outcome = results[mode]
          const result = outcome?.ok ? outcome.result : undefined
          return <article className="answer" key={mode} aria-busy={!outcome}>
            <h2>{label}</h2>
            {!outcome && <p className="muted">Đang tìm nguồn và trả lời…</p>}
            {outcome?.ok === false && <p className="error-text" role="status">
              {errorMessages[outcome.status ?? 0] ?? 'Chưa lấy được câu trả lời. Bạn có thể gửi lại câu hỏi.'}
            </p>}
            {result && <>
              <AnswerText text={result.answer} sources={result.retrieved} active onSource={(id) => setSelected({ result, id })} />
              <p className="meta">{result.retrieved.filter((node) => !node.layer).length} đoạn gốc · {result.retrieved.filter((node) => node.layer > 0).length} tóm tắt · {formatTime(result.meta)} · {result.meta.context_tokens} token</p>
            </>}
          </article>
        })}</div>
      </>}
      {canVote && <div className="feedback"><span>{candidates.length === 1 ? 'Bình chọn cho câu trả lời nhận được' : 'Chế độ nào trả lời tốt nhất?'}</span>
        {votes.map(({ mode, label }) => <button className="button outline" key={mode}
          disabled={vote.isPending || vote.isSuccess} aria-pressed={vote.isSuccess && vote.variables === mode}
          onClick={() => vote.mutate(mode)}>{label}</button>)}
        {vote.isSuccess && <span className="thanks" role="status">Đã ghi nhận bình chọn.</span>}
        {vote.isError && <span className="error-text" role="alert">Chưa gửi được bình chọn. Vui lòng thử lại.</span>}
      </div>}
    </div></div>
    <div className="composer-wrap"><form className="composer" onSubmit={(event) => {
      event.preventDefault()
      if (!input.trim() || input.length > 500 || comparison.isPending || vote.isPending) return
      vote.reset()
      setResults({})
      comparison.mutate(input.trim())
      setInput('')
    }}>
      <textarea rows={1} aria-label="Câu hỏi để so sánh" placeholder={`Nhập câu hỏi để so sánh ${modeCount} chế độ`} value={input}
        onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault()
            event.currentTarget.form?.requestSubmit()
          }
        }} />
      <div className="composer-actions"><span className={input.length > 500 ? 'error-text' : 'muted'}>{input.length}/500</span>
        <button className="button primary" disabled={!input.trim() || input.length > 500 || comparison.isPending || vote.isPending}>So sánh</button></div>
    </form></div>
    {selection && <Dialog title={selection.section} onClose={() => setSelected(null)}>
      <div className="tree"><p>{selection.text}</p>
        {selected?.result.citations.filter((item) => item.node_id === selection.node_id).map((item) =>
          <a className="text-button" key={item.pdf_page} href={pdfLink(item)} target="_blank" rel="noreferrer">Mở trang {item.page}</a>)}
        {selection.layer > 0 && <button className="text-button" onClick={() => setTree(selection.node_id)}>Xem cây nguồn</button>}
      </div>
    </Dialog>}
    {tree && <SourceTree id={tree} onClose={() => setTree(null)} />}
  </main>
}


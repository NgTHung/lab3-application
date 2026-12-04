import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { ask, feedback, type AskResponse } from './client'
import { AnswerText } from './Answer'
import { Dialog, pdfLink, SourceTree } from './Sources'

const modes = ['raptor', 'flat'] as const
const labels = ['RAPTOR', 'Chỉ đoạn gốc']
const votes = ['Cột trái tốt hơn', 'Ngang nhau', 'Cột phải tốt hơn']

export default function Compare({ initialQuestion }: { initialQuestion: string }) {
  const [input, setInput] = useState(initialQuestion)
  const [selected, setSelected] = useState<{ result: AskResponse; id: string } | null>(null)
  const [tree, setTree] = useState<string | null>(null)
  const comparison = useMutation({
    mutationFn: (question: string) => Promise.all(modes.map(async (mode) => {
      const { data } = await ask({ body: { question, mode }, throwOnError: true })
      return data
    })),
  })
  const vote = useMutation({
    mutationFn: (choice: number) => {
      const result = comparison.data?.[choice === 2 ? 1 : 0]
      if (!result || !comparison.variables) return Promise.reject(new Error('Chưa có kết quả'))
      const label = ['raptor', 'tie', 'flat'][choice]
      return feedback({ body: { question: comparison.variables, answer: result.answer, rating: 1,
        comment: `compare:${label}`, meta: result.meta }, throwOnError: true })
    },
  })

  const selection = selected?.result.retrieved.find((node) => node.node_id === selected.id)
  return <main className="main">
    <div className="scroll"><div className="column compare-page">
      <h1>So sánh chế độ tìm</h1>
      <p className="muted">Đặt cùng một câu hỏi cho RAPTOR và Chỉ đoạn gốc.</p>
      {comparison.variables && <div className="question-bubble">{comparison.variables}</div>}
      {comparison.isPending && <p role="status">Đang tìm nguồn cho hai chế độ…</p>}
      {comparison.isError && <div className="callout error" role="alert">Chưa thể so sánh. Hãy thử gửi lại câu hỏi.</div>}
      {comparison.data && <>
        <div className="comparison-grid">{comparison.data.map((result, index) => <article className="answer" key={modes[index]}>
          <h2>{labels[index]}</h2>
          <AnswerText text={result.answer} sources={result.retrieved} active onSource={(id) => setSelected({ result, id })} />
          <p className="meta">{result.retrieved.filter((node) => !node.layer).length} đoạn gốc · {result.retrieved.filter((node) => node.layer > 0).length} tóm tắt · {new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 }).format(result.meta.latency_ms / 1000)} giây · {result.meta.context_tokens} token</p>
        </article>)}</div>
        <div className="feedback"><span>Cột nào trả lời tốt hơn?</span>
          {votes.map((label, index) => <button className="button outline" key={label}
            disabled={vote.isPending || vote.isSuccess} aria-pressed={vote.isSuccess && vote.variables === index}
            onClick={() => vote.mutate(index)}>{label}</button>)}
          {vote.isSuccess && <span className="thanks" role="status">Đã ghi nhận bình chọn.</span>}
          {vote.isError && <span className="error-text" role="alert">Chưa gửi được bình chọn. Vui lòng thử lại.</span>}
        </div>
      </>}
    </div></div>
    <div className="composer-wrap"><form className="composer" onSubmit={(event) => {
      event.preventDefault()
      if (!input.trim() || input.length > 500 || comparison.isPending || vote.isPending) return
      vote.reset()
      comparison.mutate(input.trim())
      setInput('')
    }}>
      <textarea rows={1} aria-label="Câu hỏi để so sánh" placeholder="Nhập câu hỏi để so sánh hai chế độ" value={input}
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


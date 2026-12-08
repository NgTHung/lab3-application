import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import type { AskRequest, AskResponse, Citation, RetrievedNode } from './client'
import { healthOptions } from './client/@tanstack/react-query.gen'
import { askStream } from './lib/askStream'
import { AnswerFeedback, AnswerText, type FeedbackRating } from './Answer'
import Compare from './Compare'
import { Icon } from './Icons'
import { Dialog, handbook, Sources, SourceTree, type SourceSelection } from './Sources'

const suggestions = [
  ['Đào tạo', 'Điều kiện để được hoãn thi là gì?'],
  ['Đào tạo', 'Điểm BL và điểm M có tính vào điểm trung bình không?'],
  ['Khảo thí', 'Đi thi muộn bao nhiêu phút thì không được vào phòng?'],
  ['Rèn luyện', 'Điểm rèn luyện được đánh giá theo những tiêu chí nào?'],
  ['Học bổng', 'Điều kiện xét học bổng khuyến khích học tập?'],
  ['Ký túc xá', 'Sinh viên ngoại trú cần khai báo gì?'],
  ['Tổng hợp', 'Tóm tắt các hình thức kỷ luật sinh viên'],
]
const desktopQuery = '(min-width: 1280px)'
const historyKey = 'sotay-qa.history'
type HistoryEntry = { id: string; request: AskRequest; result: AskResponse; rating?: FeedbackRating }
type Turn = { id: string; request: AskRequest; sources: RetrievedNode[]; text: string; result?: AskResponse;
  status: 'searching' | 'writing' | 'complete' | 'stopped' | 'error'; error?: string }

function readHistory(): HistoryEntry[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(historyKey) ?? '[]')
    return Array.isArray(saved) ? saved.filter((entry) => entry?.id && entry.request?.question && entry.result?.meta).slice(0, 50) : []
  } catch {
    return []
  }
}

function useDesktop() {
  const [desktop, setDesktop] = useState(() => matchMedia(desktopQuery).matches)
  useEffect(() => {
    const media = matchMedia(desktopQuery)
    const update = () => setDesktop(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  return desktop
}

export default function App() {
  const health = useQuery({ ...healthOptions(), refetchInterval: 10_000, retry: false })
  const desktop = useDesktop()
  const [history, setHistory] = useState(readHistory)
  const [historyOpen, setHistoryOpen] = useState(true)
  const [mobileHistory, setMobileHistory] = useState(false)
  const [dialog, setDialog] = useState<'about' | 'clear' | null>(null)
  const [page, setPage] = useState(() => location.hash === '#so-sanh' ? 'compare' : 'ask')
  const [question, setQuestion] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [mode, setMode] = useState<'raptor' | 'flat' | 'bm25' | 'hybrid'>('raptor')
  const [budget, setBudget] = useState(3000)
  const [turn, setTurn] = useState<Turn | null>(null)
  const [selection, setSelection] = useState<SourceSelection | null>(null)
  const [showEmptySources, setShowEmptySources] = useState(true)
  const [tree, setTree] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [hiddenDetails, setHiddenDetails] = useState(false)
  const requestRef = useRef<AbortController | null>(null)
  const sourceTrigger = useRef<HTMLElement | null>(null)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const followAnswer = useRef(true)

  const busy = turn?.status === 'searching' || turn?.status === 'writing'
  const result = turn?.result
  const sources = result?.retrieved ?? turn?.sources ?? []
  const citations = result?.citations ?? []
  const offline = health.isError
  const degraded = !!health.data && (health.data.status === 'degraded' || !health.data.index_loaded)
  const status = offline ? 'Mất kết nối' : degraded ? 'Chưa sẵn sàng' : health.data ? 'Sẵn sàng' : 'Đang kết nối'
  const invalid = question.length > 500

  useEffect(() => {
    try { localStorage.setItem(historyKey, JSON.stringify(history)) } catch { /* History stays available in this session. */ }
  }, [history])
  useEffect(() => () => requestRef.current?.abort(), [])
  useEffect(() => {
    const update = () => setPage(location.hash === '#so-sanh' ? 'compare' : 'ask')
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  useEffect(() => {
    function focusQuestion(event: KeyboardEvent) {
      const target = event.target
      if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey
        && !document.querySelector('dialog[open]')
        && !(target instanceof HTMLElement && (target.closest('input, textarea, select') || target.isContentEditable))
        && textarea.current) {
        event.preventDefault()
        textarea.current.focus()
      }
    }
    window.addEventListener('keydown', focusQuestion)
    return () => window.removeEventListener('keydown', focusQuestion)
  }, [])
  useEffect(() => {
    const viewport = window.visualViewport
    if (!viewport) return
    const resize = () => document.documentElement.style.setProperty('--viewport-height', `${viewport.height}px`)
    resize()
    viewport.addEventListener('resize', resize)
    return () => {
      viewport.removeEventListener('resize', resize)
      document.documentElement.style.removeProperty('--viewport-height')
    }
  }, [])
  useEffect(() => {
    if (followAnswer.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [turn])

  function closeSources() {
    if (!selection) setShowEmptySources(false)
    setSelection(null)
    const trigger = sourceTrigger.current
    if (trigger?.isConnected) trigger.focus()
    else textarea.current?.focus()
  }

  function openSources(next: SourceSelection = {}) {
    const trigger = document.activeElement
    if (trigger instanceof HTMLElement && !trigger.closest('.sources-pane, .sheet')) sourceTrigger.current = trigger
    setSelection(next)
    if (desktop) window.requestAnimationFrame(() => document.querySelector<HTMLElement>('.sources-pane h2')?.focus())
  }

  function cancelRequest() {
    requestRef.current?.abort()
    requestRef.current = null
  }

  function newQuestion() {
    cancelRequest()
    setTurn(null)
    setShowEmptySources(true)
    setSelection(null)
    setTree(null)
    setQuestion('')
    setNotice('')
    setMobileHistory(false)
    window.requestAnimationFrame(() => {
      scroll.current?.scrollTo(0, 0)
      textarea.current?.focus()
    })
  }

  function clearHistory() {
    setHistory([])
    setDialog(null)
    newQuestion()
  }

  function restore(entry: HistoryEntry) {
    cancelRequest()
    setTurn({ ...entry, sources: entry.result.retrieved, text: entry.result.answer, status: 'complete' })
    setSelection(null)
    setQuestion('')
    setNotice('')
    setMobileHistory(false)
    followAnswer.current = false
    scroll.current?.scrollTo(0, 0)
  }

  async function run(request: AskRequest) {
    if (requestRef.current) return
    const controller = new AbortController()
    requestRef.current = controller
    const id = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`
    setQuestion('')
    setSelection(null)
    setNotice('')
    setHiddenDetails(true)
    followAnswer.current = true
    setTurn({ id, request, sources: [], text: '', status: 'searching' })
    let completed = false
    try {
      for await (const event of askStream(request, controller.signal)) {
        if (controller.signal.aborted || requestRef.current !== controller) return
        if (event.event === 'retrieved') {
          setTurn((current) => current && { ...current, sources: event.data, status: 'writing' })
          if (desktop && event.data.length) setSelection({})
        } else if (event.event === 'token') {
          setTurn((current) => current && { ...current, text: current.text + event.data.t, status: 'writing' })
        } else if (event.event === 'done') {
          completed = true
          followAnswer.current = false
          const entry = { id, request, result: event.data }
          setTurn({ ...entry, sources: event.data.retrieved, text: event.data.answer, status: 'complete' })
          if (event.data.refused) setSelection(null)
          setHistory((items) => [entry, ...items].slice(0, 50))
          break
        } else {
          if (event.data.detail.startsWith('501:')) {
            setMode('raptor')
            setNotice('Chế độ tìm này chưa hỗ trợ. Đã chuyển về RAPTOR.')
            setTurn((current) => current && { ...current, request: { ...request, mode: 'raptor' } })
          }
          throw new Error(event.data.detail)
        }
      }
      if (!completed && !controller.signal.aborted) throw new Error('Kết nối kết thúc trước khi nhận đủ câu trả lời.')
    } catch (error) {
      if (requestRef.current === controller && !controller.signal.aborted) {
        setTurn((current) => current && { ...current, status: 'error', error: error instanceof Error ? error.message : String(error) })
      }
    } finally {
      if (requestRef.current === controller) requestRef.current = null
    }
  }

  function stop() {
    cancelRequest()
    setTurn((current) => current && { ...current, status: 'stopped' })
  }

  function submitQuestion(value: string) {
    const text = value.trim()
    if (!text || value.length > 500 || busy) return
    void run({ question: text, mode: advanced ? mode : 'raptor', budget_tokens: advanced ? budget : 3000 })
  }

  function selectPdf(citation: Citation) {
    openSources({ citation })
  }

  const historyContent = <>
    <button className="button outline new-question" onClick={newQuestion}><Icon name="edit" size={18} /> Câu hỏi mới</button>
    <div className="history-list">{history.length ? history.map((entry) =>
      <button key={entry.id} aria-current={turn?.id === entry.id ? 'true' : undefined}
        onClick={() => restore(entry)}>{entry.request.question}</button>) :
      <div className="history-empty"><Icon name="history" size={24} /><p>Chưa có câu hỏi nào.</p></div>}</div>
    {!!history.length && <button className="button text-button clear-history" onClick={() => setDialog('clear')}>Xóa lịch sử</button>}
  </>

  const visibleSelection = selection ?? (desktop && showEmptySources && (!turn || turn.status === 'searching') ? {} : null)
  const sourceContent = visibleSelection && <Sources nodes={sources} citations={citations} selection={visibleSelection}
    onClose={closeSources} onPdf={selectPdf} onList={() => {
      if (selection?.citation) setSelection({ nodeId: selection.nodeId })
    }}
    onTree={setTree} advanced={advanced} mobile={!desktop} />
  const disclaimer = <p className="disclaimer">Câu trả lời do AI tạo và có thể sai. Hãy kiểm tra trang gốc trước khi nộp đơn hay ra quyết định.</p>

  return <div className="app">
    <header className="app-header">
      {page === 'compare' ? <a className="icon-button" href="#" aria-label="Quay lại hỏi đáp"><Icon name="back" /></a> :
        <button className="icon-button" aria-label="Lịch sử" aria-expanded={desktop ? historyOpen : mobileHistory}
          onClick={() => desktop ? setHistoryOpen((open) => !open) : setMobileHistory(true)}><Icon name="menu" /></button>}
      <span className="brand"><span className="brand-mark"><Icon name={page === 'compare' ? 'compare' : 'book'} size={18} /></span>
        {page === 'compare' ? 'So sánh' : <span>Sổ tay SV<span className="brand-suffix"> Hỏi đáp</span></span>}</span>
      <div className="header-end">
        {health.data?.mock && <span className="mock-tag">Dữ liệu mẫu</span>}
        <span role="status" aria-label={`Hệ thống: ${status}`} className={`health ${offline ? 'offline' : degraded ? 'degraded' : health.data ? 'ready' : ''}`}>
          <span className="dot" /><span className="health-label">{status}</span></span>
        <button className="icon-button" aria-label="Giới thiệu" onClick={() => setDialog('about')}><Icon name="info" /></button>
      </div>
    </header>
    {(offline || degraded) && <div className={`banner ${offline ? 'error' : 'refusal'}`} role="status">
      <Icon name="warning" size={18} /><span>{offline ? 'Không kết nối được với máy chủ.' : 'Hệ thống chưa tải xong dữ liệu sổ tay.'}</span>
      <button className="text-button" onClick={() => void health.refetch()}>Kiểm tra lại</button>
    </div>}
    {page === 'compare' ? <Compare initialQuestion={turn?.request.question ?? question} /> : <div className="app-body">
      {desktop && historyOpen && <aside className="history-pane" aria-label="Lịch sử">
        <div className="pane-heading"><h2>Lịch sử</h2><button className="icon-button" aria-label="Gập lịch sử"
          onClick={() => setHistoryOpen(false)}><Icon name="panel" size={18} /></button></div>
        {historyContent}
      </aside>}
      <main className="main">
        <div className="scroll" ref={scroll} onScroll={(event) => {
          const pane = event.currentTarget
          followAnswer.current = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 80
        }}>
          <div className="column">
            {!turn ? <>
              <h1 className="hello">Bạn muốn tìm gì trong Sổ tay Sinh viên?</h1>
              <p className="intro">Trả lời dựa trên Sổ tay Sinh viên 2023–2024, có dẫn trang để bạn kiểm tra.</p>
              <div className="suggestions">{suggestions.map(([topic, suggestion]) => <button className="suggestion" key={suggestion}
                onClick={() => submitQuestion(suggestion)}>
                <span><span className="topic">{topic}</span><span>{suggestion}</span></span><Icon name="diagonal" size={18} />
              </button>)}</div>
              {disclaimer}
            </> : <>
              <h1 className="visually-hidden">Hỏi đáp Sổ tay Sinh viên</h1>
              <div className="question-bubble">{turn.request.question}</div>
              <span className="visually-hidden" role="status">{result ? 'Đã nhận câu trả lời.' : ''}</span>
              <section aria-busy={busy} aria-label="Câu trả lời" className="answer-area">
                {turn.status === 'searching' || (busy && !turn.text) ? <div className="answer">
                  <div className="status-line"><span className="dots" aria-hidden="true"><i /><i /><i /></span>
                    {turn.status === 'searching' ? 'Đang tìm trong sổ tay…' : 'Đang viết câu trả lời…'}</div>
                  <div className="skeleton" aria-hidden="true"><span /><span /><span /></div>
                </div> : null}
                {turn.status === 'error' && <div className="callout error" role="alert"><Icon name="warning" />
                  <div><h2>Chưa thể trả lời câu hỏi</h2><p>Đã xảy ra lỗi khi xử lý. Bạn có thể thử lại.</p>
                    <div className="actions"><button className="button outline" onClick={() => void run(turn.request)}>Thử lại</button>
                      <button className="text-button" onClick={() => setHiddenDetails((hidden) => !hidden)}>
                        {hiddenDetails ? 'Xem chi tiết' : 'Ẩn chi tiết'}</button></div>
                    {!hiddenDetails && <p className="error-detail">{turn.error}</p>}</div>
                </div>}
                {turn.status === 'stopped' && <div className="status-line">Đã dừng tạo câu trả lời.
                  <button className="text-button" onClick={() => void run(turn.request)}>Thử lại</button></div>}
                {result?.refused ? <div className="callout refusal"><Icon name="warning" />
                  <div><h2>Không tìm thấy câu trả lời trong sổ tay</h2><p>{result.answer}</p>
                    <div className="actions"><button className="button outline" onClick={() => {
                      setQuestion(turn.request.question); textarea.current?.focus()
                    }}>Sửa câu hỏi</button>
                    {!!sources.length && <button className="text-button" onClick={() => openSources()}>Xem những gì đã tìm</button>}</div></div>
                </div> : (turn.text || result) && <article className="answer">
                  <div className={busy ? 'writing' : ''}><AnswerText text={result?.answer ?? turn.text} sources={sources}
                    active={!!result} onSource={(nodeId) => openSources({ nodeId })} /></div>
                  {!!citations.length && <div className="citation-list"><h2>Nguồn trong sổ tay</h2>
                    {citations.map((citation, index) => {
                      const sourceIndex = sources.findIndex((node) => node.node_id === citation.node_id)
                      return <button key={`${citation.node_id}-${index}`} onClick={() => selectPdf(citation)}>
                        <span className="cite">{sourceIndex === -1 ? index + 1 : sourceIndex + 1}</span>
                        <span><strong>Trang {citation.page}</strong> · {citation.section}</span>
                        <Icon name="diagonal" size={16} />
                      </button>
                    })}</div>}
                </article>}
                {result && <div className="result-footer">
                  <p className={`meta${advanced ? ' technical' : ''}`}>Trả lời trong {new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 }).format(result.meta.latency_ms / 1000)} giây
                    {!!sources.length && ` · ${sources.length} nguồn`}
                    {advanced && ` · ${result.meta.mode} · ${result.meta.model} · ${result.meta.context_tokens}/${result.meta.budget_tokens} token · index ${result.meta.index_version}`}</p>
                  <AnswerFeedback key={turn.id} id={turn.id} question={turn.request.question} result={result}
                    rating={history.find((entry) => entry.id === turn.id)?.rating ?? 0}
                    onRatingChange={(rating) => setHistory((items) => items.map((entry) =>
                      entry.id === turn.id ? { ...entry, rating } : entry))} />
                </div>}
              </section>
            </>}
          </div>
        </div>
        <div className="composer-wrap">
          {!!sources.length && !result?.refused && !(desktop && visibleSelection) && <button className="source-toggle" onClick={() => openSources()}>
            <Icon name="book" size={18} /> <span>Nguồn trong sổ tay <span className="muted">· {sources.length}</span></span>
            <span className="source-toggle-chevron"><Icon name="down" size={16} /></span>
          </button>}
          {notice && <p className="notice" role="status">{notice}</p>}
          <form className={`composer${invalid ? ' invalid' : ''}`} onSubmit={(event) => {
            event.preventDefault()
            submitQuestion(question)
          }}>
            <textarea ref={textarea} rows={1} aria-label="Câu hỏi của bạn" placeholder="Ví dụ: Điều kiện để được hoãn thi là gì?"
              aria-invalid={invalid} aria-describedby={invalid ? 'question-error' : undefined}
              value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  event.currentTarget.form?.requestSubmit()
                }
              }} />
            {invalid && <p id="question-error" className="error-text">Câu hỏi tối đa 500 ký tự.</p>}
            {advanced && <div className="advanced">
              <label>Chế độ tìm<select value={mode} onChange={(event) => setMode(event.target.value as 'raptor' | 'flat' | 'bm25' | 'hybrid')}>
                <option value="raptor">RAPTOR</option><option value="flat">Chỉ đoạn gốc</option>
                <option value="bm25">BM25</option><option value="hybrid">Hybrid (BM25 + ngữ nghĩa)</option>
              </select></label>
              <label>Lượng ngữ cảnh · {budget} token <input type="range" min={200} max={16000} step={100} value={budget}
                onChange={(event) => setBudget(Number(event.target.value))} /></label>
              <a className="button outline" href="#so-sanh"><Icon name="compare" size={16} /> So sánh</a>
            </div>}
            <div className="composer-actions">
              <button className="text-button settings" type="button" aria-expanded={advanced} onClick={() => setAdvanced((open) => !open)}>
                <Icon name="sliders" size={16} /> Chế độ nâng cao
              </button>
              {question.length > 0 && <span className={invalid ? 'error-text' : 'muted'}>{question.length}/500</span>}
              {busy ? <button type="button" className="button send stop" onClick={stop}>Dừng <Icon name="stop" size={16} /></button> :
                <button className="button primary send" disabled={!question.trim() || invalid}>Hỏi <Icon name="up" size={18} /></button>}
            </div>
          </form>
          {turn && disclaimer}
        </div>
      </main>
      {desktop && visibleSelection && <aside className="sources-pane" aria-label="Nguồn trong sổ tay" onKeyDown={(event) => {
        if (event.key === 'Escape') closeSources()
      }}>{sourceContent}</aside>}
    </div>}
    {!desktop && mobileHistory && <Dialog title="Lịch sử" className="drawer" onClose={() => setMobileHistory(false)}>{historyContent}</Dialog>}
    {!desktop && selection && page === 'ask' && <Dialog title="Nguồn trong sổ tay" className="sheet" onClose={closeSources}>{sourceContent}</Dialog>}
    {tree && <SourceTree id={tree} onClose={() => setTree(null)} />}
    {dialog === 'about' && <Dialog title="Giới thiệu" onClose={() => setDialog(null)}>
      <div className="dialog-body"><h3>Sổ tay SV Hỏi đáp</h3><p>Tra cứu Sổ tay Sinh viên 2023–2024 của Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Câu trả lời dẫn nguồn để bạn đối chiếu với tài liệu gốc.</p>
        <a className="button outline" href={handbook} target="_blank" rel="noreferrer">Mở Sổ tay Sinh viên (PDF)</a></div>
    </Dialog>}
    {dialog === 'clear' && <Dialog title="Xóa lịch sử?" onClose={() => setDialog(null)}>
      <div className="dialog-body"><p>Các câu hỏi đã lưu trên trình duyệt này sẽ bị xóa.</p>
        <div className="actions"><button className="button outline" onClick={() => setDialog(null)}>Hủy</button>
          <button className="button danger" onClick={clearHistory}>Xóa lịch sử</button></div></div>
    </Dialog>}
  </div>
}

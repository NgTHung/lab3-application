import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { healthOptions } from './client/@tanstack/react-query.gen'
import { askStream } from './lib/askStream'
import { activeConversationKey, readActiveConversation, requestHistory, type Turn, type TurnRequest } from './lib/chatHistory'
import { useChatHistory } from './lib/useChatHistory'
import type { FeedbackRating } from './Answer'
import ChatTurn from './ChatTurn'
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
type ActiveRequest = { controller: AbortController; conversationId: string; turn: Turn }

function createId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`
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
  const { history, historyReady, historyError, evictedChats, changeHistory, retryHistory } = useChatHistory()
  const [activeId, setActiveId] = useState(readActiveConversation)
  const [historyOpen, setHistoryOpen] = useState(true)
  const [mobileHistory, setMobileHistory] = useState(false)
  const [dialog, setDialog] = useState<'about' | 'clear' | null>(null)
  const [page, setPage] = useState(() => location.hash === '#so-sanh' ? 'compare' : 'ask')
  const [question, setQuestion] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [mode, setMode] = useState<'raptor' | 'flat' | 'bm25' | 'hybrid'>('raptor')
  const [budget, setBudget] = useState(3000)
  const [pendingTurn, setPendingTurn] = useState<Turn | null>(null)
  const [selection, setSelection] = useState<{ turnId: string; details: SourceSelection } | null>(null)
  const [showEmptySources, setShowEmptySources] = useState(true)
  const [tree, setTree] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  const [announceError, setAnnounceError] = useState(false)
  const requestRef = useRef<ActiveRequest | null>(null)
  const sourceTrigger = useRef<HTMLElement | null>(null)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const followAnswer = useRef(true)

  const conversation = history.find((item) => item.id === activeId)
  const turns = conversation?.turns.map((turn) => pendingTurn?.id === turn.id ? pendingTurn : turn) ?? []
  const latestTurn = turns.at(-1)
  const busy = pendingTurn !== null
  const sourceTurn = selection ? turns.find((turn) => turn.id === selection.turnId) : latestTurn
  const latestSources = latestTurn?.result?.retrieved ?? latestTurn?.sources ?? []
  const offline = health.isError
  const degraded = !!health.data && (health.data.status === 'degraded' || !health.data.index_loaded)
  const status = offline ? 'Mất kết nối' : degraded ? 'Chưa sẵn sàng' : health.data ? 'Sẵn sàng' : 'Đang kết nối'
  const invalid = question.length > 500

  useEffect(() => {
    try {
      if (activeId) sessionStorage.setItem(activeConversationKey, activeId)
      else sessionStorage.removeItem(activeConversationKey)
    } catch { /* The active conversation is still available until reload. */ }
  }, [activeId])
  useEffect(() => () => requestRef.current?.controller.abort(), [])
  useEffect(() => {
    if (conversation || !busy || !requestRef.current) return
    const active = requestRef.current
    requestRef.current = null
    active.controller.abort()
    setPendingTurn(null)
    setSelection(null)
  }, [conversation, busy])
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
  }, [activeId, latestTurn, page])

  function closeSources() {
    if (!selection) setShowEmptySources(false)
    setSelection(null)
    const trigger = sourceTrigger.current
    if (trigger?.isConnected) trigger.focus()
    else textarea.current?.focus()
  }

  function openSources(turnId: string, details: SourceSelection = {}) {
    const trigger = document.activeElement
    if (trigger instanceof HTMLElement && !trigger.closest('.sources-pane, .sheet')) sourceTrigger.current = trigger
    setSelection({ turnId, details })
    if (desktop) window.requestAnimationFrame(() => document.querySelector<HTMLElement>('.sources-pane h2')?.focus())
  }

  function stop() {
    const active = requestRef.current
    if (!active) return
    requestRef.current = null
    active.controller.abort()
    setPendingTurn(null)
    changeHistory({ type: 'update', conversationId: active.conversationId, turn: { ...active.turn, status: 'stopped' } })
  }

  function openConversation(id: string | null) {
    setMobileHistory(false)
    if (id !== null && id === activeId) return
    stop()
    setActiveId(id)
    setShowEmptySources(true)
    setSelection(null)
    setTree(null)
    setQuestion('')
    setNotice('')
    setAnnounceError(false)
    followAnswer.current = true
    if (id === null) window.requestAnimationFrame(() => textarea.current?.focus())
  }

  function clearHistory() {
    openConversation(null)
    changeHistory({ type: 'clear' })
    setDialog(null)
  }

  async function run(request: TurnRequest, retryId?: string) {
    if (requestRef.current || !historyReady) return
    const controller = new AbortController()
    const conversationId = conversation?.id ?? createId()
    const id = retryId ?? createId()
    const active: ActiveRequest = { controller, conversationId, turn: { id, request, status: 'searching' } }
    const previousTurns = conversation?.turns ?? []
    const retryIndex = previousTurns.findIndex((turn) => turn.id === retryId)
    const context = requestHistory(retryIndex < 0 ? previousTurns : previousTurns.slice(0, retryIndex))
    requestRef.current = active
    setActiveId(conversationId)
    if (!retryId) {
      changeHistory({ type: 'append', conversationId, turn: { id, request, status: 'stopped' } })
      setQuestion('')
    }
    setSelection(null)
    setNotice('')
    setAnnounceError(false)
    followAnswer.current = retryIndex < 0 || retryIndex === previousTurns.length - 1
    setPendingTurn(active.turn)
    try {
      for await (const event of askStream({ ...request, history: context }, controller.signal)) {
        if (controller.signal.aborted || requestRef.current !== active) return
        if (event.event === 'retrieved') {
          active.turn = { ...active.turn, sources: event.data, status: 'writing' }
          if (desktop && event.data.length) setSelection((current) => current ?? { turnId: id, details: {} })
        } else if (event.event === 'token') {
          active.turn = { ...active.turn, text: (active.turn.text ?? '') + event.data.t, status: 'writing' }
        } else if (event.event === 'done') {
          // Returning from the generator can still wait for the stream's cleanup.
          requestRef.current = null
          changeHistory({ type: 'update', conversationId, turn: { id, request, result: event.data, status: 'complete' } })
          setPendingTurn(null)
          if (event.data.refused) setSelection((current) => current?.turnId === id ? null : current)
          return
        } else {
          if (event.data.detail.startsWith('501:')) {
            setMode('raptor')
            setNotice('Chế độ tìm này chưa hỗ trợ. Đã chuyển về RAPTOR.')
            active.turn = { ...active.turn, request: { ...request, mode: 'raptor' } }
          }
          throw new Error(event.data.detail)
        }
        setPendingTurn(active.turn)
      }
      throw new Error('Kết nối kết thúc trước khi nhận đủ câu trả lời.')
    } catch (error) {
      if (requestRef.current === active && !controller.signal.aborted) {
        const failedTurn: Turn = { ...active.turn, status: 'error', error: error instanceof Error ? error.message : String(error) }
        changeHistory({ type: 'update', conversationId, turn: failedTurn })
        setPendingTurn(null)
        setAnnounceError(true)
      }
    } finally {
      if (requestRef.current === active) requestRef.current = null
    }
  }

  function updateRating(turnId: string, rating: FeedbackRating) {
    if (activeId) changeHistory({ type: 'rating', conversationId: activeId, turnId, rating })
  }

  function submitQuestion(value: string) {
    const text = value.trim()
    if (!text || value.length > 500 || busy) return
    void run({ question: text, mode: advanced ? mode : 'raptor', budget_tokens: advanced ? budget : 3000 })
  }

  function editQuestion(value: string) {
    setQuestion(value)
    textarea.current?.focus()
  }

  const historyContent = <>
    <button className="button outline new-conversation" onClick={() => openConversation(null)}><Icon name="edit" size={18} /> Cuộc trò chuyện mới</button>
    <div className="history-list">{history.length ? history.map((entry) =>
      <button key={entry.id} aria-current={activeId === entry.id ? 'true' : undefined}
        title={entry.turns[0].request.question}
        onClick={() => openConversation(entry.id)}>{entry.turns[0].request.question}</button>) :
      <div className="history-empty"><Icon name="history" size={24} />
        <p>{historyReady ? 'Chưa có cuộc trò chuyện nào.' : 'Đang tải lịch sử…'}</p></div>}</div>
    {!!history.length && <button className="button text-button clear-history" disabled={!historyReady}
      onClick={() => setDialog('clear')}>Xóa lịch sử</button>}
  </>

  const visibleSelection = (sourceTurn && selection?.details)
    ?? (desktop && showEmptySources && (!latestTurn || latestTurn.status === 'searching') ? {} : null)
  const sourceContent = visibleSelection && <Sources key={sourceTurn?.id}
    nodes={sourceTurn?.result?.retrieved ?? sourceTurn?.sources ?? []} citations={sourceTurn?.result?.citations ?? []}
    selection={visibleSelection} onClose={closeSources}
    onPdf={(citation) => {
      if (sourceTurn) openSources(sourceTurn.id, { citation })
    }} onList={() => {
      if (selection?.details.citation) setSelection({ ...selection, details: { nodeId: selection.details.nodeId } })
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
    <span className="visually-hidden" role="alert">{announceError ? 'Chưa thể trả lời câu hỏi. Bạn có thể thử lại.' : ''}</span>
    {historyError && <div className="banner refusal" role="status">
      <Icon name="warning" size={18} /><span>Không thể lưu hoặc đồng bộ lịch sử. Những thay đổi chưa lưu vẫn còn trong tab này.</span>
      <button className="text-button" onClick={retryHistory}>Thử lại</button>
    </div>}
    {evictedChats > 0 && <div className="banner refusal" role="status">
      <Icon name="warning" size={18} /><span>Đã xóa {evictedChats} cuộc trò chuyện cũ để có chỗ lưu lịch sử mới.</span>
    </div>}
    {page === 'compare' ? <Compare initialQuestion={latestTurn?.request.question ?? question} /> : <div className="app-body">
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
            {!latestTurn ? <>
              <h1 className="hello">Bạn muốn tìm gì trong Sổ tay Sinh viên?</h1>
              <p className="intro">Trả lời dựa trên Sổ tay Sinh viên 2023–2024, có dẫn trang để bạn kiểm tra.</p>
              <div className="suggestions">{suggestions.map(([topic, suggestion]) => <button className="suggestion" key={suggestion} disabled={!historyReady}
                onClick={() => submitQuestion(suggestion)}>
                <span><span className="topic">{topic}</span><span>{suggestion}</span></span><Icon name="diagonal" size={18} />
              </button>)}</div>
              {disclaimer}
            </> : <>
              <h1 className="visually-hidden">Hỏi đáp Sổ tay Sinh viên</h1>
              {turns.map((turn) => <ChatTurn key={turn.id} turn={turn} advanced={advanced}
                canRetry={historyReady && !busy} onRetry={() => void run(turn.request, turn.id)}
                onEdit={() => editQuestion(turn.request.question)}
                onSources={(details) => openSources(turn.id, details)}
                onRatingChange={(rating) => updateRating(turn.id, rating)} />)}
            </>}
          </div>
        </div>
        <div className="composer-wrap">
          {latestTurn && !!latestSources.length && !latestTurn.result?.refused && !(desktop && selection?.turnId === latestTurn.id) &&
          <button className="source-toggle" onClick={() => openSources(latestTurn.id)}>
            <Icon name="book" size={18} /> <span>Nguồn trong sổ tay <span className="muted">· {latestSources.length}</span></span>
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
                <button className="button primary send" disabled={!historyReady || !question.trim() || invalid}>Hỏi <Icon name="up" size={18} /></button>}
            </div>
          </form>
          {latestTurn && disclaimer}
        </div>
      </main>
      {desktop && visibleSelection && <aside className="sources-pane" aria-label="Nguồn trong sổ tay" onKeyDown={(event) => {
        if (event.key === 'Escape') closeSources()
      }}>{sourceContent}</aside>}
    </div>}
    {!desktop && mobileHistory && <Dialog title="Lịch sử" className="drawer" onClose={() => setMobileHistory(false)}>{historyContent}</Dialog>}
    {!desktop && selection && sourceTurn && page === 'ask' && <Dialog title="Nguồn trong sổ tay" className="sheet" onClose={closeSources}>{sourceContent}</Dialog>}
    {tree && <SourceTree id={tree} onClose={() => setTree(null)} />}
    {dialog === 'about' && <Dialog title="Giới thiệu" onClose={() => setDialog(null)}>
      <div className="dialog-body"><h3>Sổ tay SV Hỏi đáp</h3><p>Tra cứu Sổ tay Sinh viên 2023–2024 của Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM. Câu trả lời dẫn nguồn để bạn đối chiếu với tài liệu gốc.</p>
        <a className="button outline" href={handbook} target="_blank" rel="noreferrer">Mở Sổ tay Sinh viên (PDF)</a></div>
    </Dialog>}
    {dialog === 'clear' && <Dialog title="Xóa lịch sử?" onClose={() => setDialog(null)}>
      <div className="dialog-body"><p>Các cuộc trò chuyện đã lưu trên trình duyệt này sẽ bị xóa.</p>
        <div className="actions"><button className="button outline" onClick={() => setDialog(null)}>Hủy</button>
          <button className="button danger" onClick={clearHistory}>Xóa lịch sử</button></div></div>
    </Dialog>}
  </div>
}

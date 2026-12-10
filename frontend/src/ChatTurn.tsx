import { useState } from 'react'
import { AnswerFeedback, AnswerText, type FeedbackRating } from './Answer'
import { Icon } from './Icons'
import type { SourceSelection } from './Sources'
import type { Turn } from './lib/chatHistory'

export default function ChatTurn({ turn, advanced, canRetry, onRetry, onEdit, onSources, onRatingChange }: {
  turn: Turn
  advanced: boolean
  canRetry: boolean
  onRetry: () => void
  onEdit: () => void
  onSources: (details?: SourceSelection) => void
  onRatingChange: (rating: FeedbackRating) => void
}) {
  const [showError, setShowError] = useState(false)
  const { result, status } = turn
  const sources = result?.retrieved ?? turn.sources ?? []
  const citations = result?.citations ?? []
  const text = result?.answer ?? turn.text ?? ''
  const busy = status === 'searching' || status === 'writing'

  function retry() {
    setShowError(false)
    onRetry()
  }

  return <div className="chat-turn">
    <div className="question-bubble">{turn.request.question}</div>
    <span className="visually-hidden" role="status">{result ? 'Đã nhận câu trả lời.' : ''}</span>
    <section aria-busy={busy} aria-label="Câu trả lời" className="answer-area">
      {busy && !text && <div className="answer">
        <div className="status-line"><span className="dots" aria-hidden="true"><i /><i /><i /></span>
          {status === 'searching' ? 'Đang tìm trong sổ tay…' : 'Đang viết câu trả lời…'}</div>
        <div className="skeleton" aria-hidden="true"><span /><span /><span /></div>
      </div>}
      {status === 'error' && <div className="callout error" role="alert"><Icon name="warning" />
        <div><h2>Chưa thể trả lời câu hỏi</h2><p>Đã xảy ra lỗi khi xử lý. Bạn có thể thử lại.</p>
          <div className="actions"><button className="button outline" onClick={retry} disabled={!canRetry}>Thử lại</button>
            <button className="text-button" onClick={() => setShowError((show) => !show)}>
              {showError ? 'Ẩn chi tiết' : 'Xem chi tiết'}</button></div>
          {showError && <p className="error-detail">{turn.error}</p>}</div>
      </div>}
      {status === 'stopped' && <div className="status-line">Đã dừng tạo câu trả lời.
        <button className="text-button" onClick={retry} disabled={!canRetry}>Thử lại</button></div>}
      {result?.refused ? <div className="callout refusal"><Icon name="warning" />
        <div><h2>Không tìm thấy câu trả lời trong sổ tay</h2><p>{result.answer}</p>
          <div className="actions"><button className="button outline" onClick={onEdit}>Sửa câu hỏi</button>
            {!!sources.length && <button className="text-button" onClick={() => onSources()}>Xem những gì đã tìm</button>}</div></div>
      </div> : (text || result) && <article className="answer">
        <div className={busy ? 'writing' : ''}><AnswerText text={text} sources={sources}
          active={!!result} onSource={(nodeId) => onSources({ nodeId })} /></div>
        {!!citations.length && <div className="citation-list"><h2>Nguồn trong sổ tay</h2>
          {citations.map((citation, index) => {
            const sourceIndex = sources.findIndex((node) => node.node_id === citation.node_id)
            return <button key={`${citation.node_id}-${index}`} onClick={() => onSources({ citation })}>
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
        <AnswerFeedback id={turn.id} question={turn.request.question} result={result}
          rating={turn.rating ?? 0} onRatingChange={onRatingChange} />
      </div>}
    </section>
  </div>
}

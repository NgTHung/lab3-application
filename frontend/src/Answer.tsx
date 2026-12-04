import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { feedback, type AskResponse, type RetrievedNode } from './client'
import { Icon } from './Icons'

export function AnswerText({ text, sources, active, onSource }: {
  text: string
  sources: RetrievedNode[]
  active: boolean
  onSource: (nodeId: string) => void
}) {
  return <div className="answer-text">{text.split(/(\[\d+\])/g).map((part, index) => {
    const match = /^\[(\d+)\]$/.exec(part)
    if (!match) return part
    const node = sources[Number(match[1]) - 1]
    if (!active || !node) return <span className="cite pending" key={index}>{match[1]}</span>
    return <button className="cite" key={index} onClick={() => onSource(node.node_id)}
      aria-label={`Nguồn ${match[1]}: ${node.section}, trang ${node.pages.join(', ')}`}>{match[1]}</button>
  })}</div>
}

export function AnswerFeedback({ question, result }: { question: string; result: AskResponse }) {
  const [comment, setComment] = useState('')
  const [showComment, setShowComment] = useState(false)
  const vote = useMutation({
    mutationFn: ({ rating, note }: { rating: 1 | -1; note?: string }) => feedback({
      body: { question, answer: result.answer, rating, comment: note, meta: result.meta },
      throwOnError: true,
    }),
  })

  return <div className="feedback">
    <span>Câu trả lời có hữu ích không?</span>
    <button className="icon-button vote" aria-label="Hữu ích" aria-pressed={vote.isSuccess && vote.variables.rating === 1}
      disabled={vote.isPending || vote.isSuccess} onClick={() => vote.mutate({ rating: 1 })}><Icon name="thumbs" size={16} /></button>
    <button className="icon-button vote downvote" aria-label="Không hữu ích" aria-pressed={vote.isSuccess && vote.variables.rating === -1}
      disabled={vote.isPending || vote.isSuccess} onClick={() => setShowComment(true)}><Icon name="thumbs" size={16} /></button>
    {vote.isSuccess && <span role="status" className="thanks">Cảm ơn bạn đã góp ý!</span>}
    {vote.isError && <span role="alert" className="error-text">Chưa gửi được phản hồi. Vui lòng thử lại.</span>}
    {showComment && !vote.isSuccess && <form className="feedback-form" onSubmit={(event) => {
      event.preventDefault()
      vote.mutate({ rating: -1, note: comment.trim() || undefined })
    }}>
      <textarea aria-label="Góp ý" placeholder="Bạn muốn câu trả lời cải thiện điều gì?" value={comment} maxLength={2000} onChange={(event) => setComment(event.target.value)} />
      <div className="actions"><button type="button" className="button" onClick={() => setShowComment(false)}>Hủy</button>
        <button className="button primary" disabled={vote.isPending}>Gửi góp ý</button></div>
    </form>}
  </div>
}


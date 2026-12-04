import { useIsMutating, useMutation } from '@tanstack/react-query'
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

export type FeedbackRating = 1 | -1 | 0

export function AnswerFeedback({ id, question, result, rating, onRatingChange }: {
  id: string
  question: string
  result: AskResponse
  rating: FeedbackRating
  onRatingChange: (rating: FeedbackRating) => void
}) {
  const [comment, setComment] = useState('')
  const [showComment, setShowComment] = useState(false)
  const mutationKey = ['answer-feedback', id]
  const pending = useIsMutating({ mutationKey }) > 0
  const vote = useMutation({
    mutationKey,
    mutationFn: ({ rating, note }: { rating: FeedbackRating; note?: string }) => feedback({
      body: { feedback_id: id, question, answer: result.answer, rating, comment: note, meta: result.meta },
      throwOnError: true,
    }),
    onSuccess: (_, { rating, note }) => {
      onRatingChange(rating)
      setShowComment(rating === -1 && note === undefined)
      setComment('')
    },
  })

  function toggleRating(value: 1 | -1) {
    if (!pending && !vote.isPending) vote.mutate({ rating: rating === value ? 0 : value })
  }

  return <div className="feedback">
    <span>Câu trả lời có hữu ích không?</span>
    <button className="icon-button vote" aria-label="Hữu ích" aria-pressed={rating === 1}
      disabled={pending} onClick={() => toggleRating(1)}><Icon name="thumbs" size={16} /></button>
    <button className="icon-button vote downvote" aria-label="Không hữu ích" aria-pressed={rating === -1}
      disabled={pending} onClick={() => toggleRating(-1)}><Icon name="thumbs" size={16} /></button>
    {vote.isSuccess && <span role="status" className="thanks">{rating === 0 ? 'Đã rút đánh giá.' : 'Cảm ơn bạn đã góp ý!'}</span>}
    {vote.isError && <span role="alert" className="error-text">Chưa gửi được phản hồi. Vui lòng thử lại.</span>}
    {showComment && rating === -1 && <form className="feedback-form" onSubmit={(event) => {
      event.preventDefault()
      const note = comment.trim()
      if (note && !pending && !vote.isPending) vote.mutate({ rating: -1, note })
    }}>
      <textarea aria-label="Góp ý" placeholder="Bạn muốn câu trả lời cải thiện điều gì?" value={comment} maxLength={2000} onChange={(event) => setComment(event.target.value)} />
      <div className="actions"><button type="button" className="button" onClick={() => setShowComment(false)}>Bỏ qua</button>
        <button className="button primary" disabled={pending || !comment.trim()}>Gửi góp ý</button></div>
    </form>}
  </div>
}


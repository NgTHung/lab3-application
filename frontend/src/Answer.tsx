import { useIsMutating, useMutation } from '@tanstack/react-query'
import { useDeferredValue, useLayoutEffect, useMemo, useRef, useState } from 'react'
import Markdown, { type Components, type Options } from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import rehypeSanitize, { defaultSchema, type Options as SanitizeOptions } from 'rehype-sanitize'
import remarkBreaks from 'remark-breaks'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { feedback, type AskResponse, type RetrievedNode } from './client'
import { Icon } from './Icons'
import { useMathPlugin } from './lib/math'
import { prepareMarkdown } from './lib/prepareMarkdown'
import { citationNumber, rehypeCitations } from './lib/rehypeCitations'

// remark-breaks keeps single line breaks, as the plain-text answer did.
const remarkPlugins: Options['remarkPlugins'] = [remarkGfm, remarkMath, remarkBreaks]

// HTML in the answer is model output. GitHub's allow-list keeps formatting tags
// (b, sup, br, tables…) and drops scripts, event handlers, inline styles and
// unsafe URLs. <style> is removed with its content, and math classes stay so
// KaTeX, which runs after sanitizing, can find the formulas.
const sanitizeSchema: SanitizeOptions = {
  ...defaultSchema,
  tagNames: [...(defaultSchema.tagNames ?? []), 'u'],
  strip: [...(defaultSchema.strip ?? []), 'style'],
  attributes: { ...defaultSchema.attributes, code: [['className', /^language-./, 'math-inline', 'math-display']] },
}
const rehypePlugins: NonNullable<Options['rehypePlugins']> = [rehypeRaw, rehypeCitations, [rehypeSanitize, sanitizeSchema]]
// rehype-sanitize adds the user-content- prefix to ids itself; doing it here too doubles it.
const remarkRehypeOptions: Options['remarkRehypeOptions'] = { clobberPrefix: '', footnoteLabel: 'Chú thích' }

// Images are dropped so an answer cannot make the browser load outside URLs.
export function AnswerText({ text, sources, active, onSource }: {
  text: string
  sources: RetrievedNode[]
  active: boolean
  onSource: (nodeId: string) => void
}) {
  // While streaming, the whole answer is parsed again for every chunk. A deferred
  // value lets React drop the in-between chunks when parsing can't keep up and
  // render every chunk when it can. The memo below keeps the urgent render, which
  // still sees the old text, from parsing it a second time.
  const deferredText = useDeferredValue(text)
  const markdown = useMemo(() => prepareMarkdown(deferredText), [deferredText])
  const math = useMathPlugin(markdown)
  // The parent passes a new onSource on every render; reading it through a ref
  // keeps it out of the memo.
  const onSourceRef = useRef(onSource)
  useLayoutEffect(() => { onSourceRef.current = onSource })
  const content = useMemo(() => {
    const components: Components = {
      // Answer headings rank below the page and section headings.
      h1: 'h3',
      h2: 'h3',
      a: ({ node, href, title, children }) => {
        const number = citationNumber(href)
        if (number === null) {
          // The "↩" link back from a footnote has nowhere useful to go.
          if (node?.properties.dataFootnoteBackref !== undefined) return null
          // No href: the link had no URL, or react-markdown removed an unsafe one.
          // "#…" links would change the app's hash route, so they stay plain text.
          if (!href || href.startsWith('#')) return <>{children}</>
          return <a href={href} title={title} target="_blank" rel="noreferrer">{children}</a>
        }
        const source = sources[Number(number) - 1]
        if (!active || !source) return <span className="cite pending">{number}</span>
        return <button className="cite" onClick={() => onSourceRef.current(source.node_id)}
          aria-label={`Nguồn ${number}: ${source.section}, trang ${source.pages.join(', ')}`}>{number}</button>
      },
      // Wide tables scroll sideways instead of stretching the answer.
      table: ({ children }) => <div className="table-wrap"><table>{children}</table></div>,
    }
    return <Markdown remarkPlugins={remarkPlugins} rehypePlugins={math ? [...rehypePlugins, math] : rehypePlugins} remarkRehypeOptions={remarkRehypeOptions}
      components={components}
      disallowedElements={['img', 'picture']}>{markdown}</Markdown>
  }, [markdown, math, sources, active])
  return <div className="answer-text">{content}</div>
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


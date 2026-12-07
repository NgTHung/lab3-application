import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { Citation, RetrievedNode } from './client'
import { getNodeOptions } from './client/@tanstack/react-query.gen'
import { Icon } from './Icons'

// The backend serves the PDF; prefix its origin when the frontend is hosted elsewhere.
export const handbook = `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')}/static/sotay.pdf`
export const pdfLink = (citation: Citation) => `${handbook}#page=${citation.pdf_page}`

export function Dialog({ title, className = '', children, onClose }: {
  title: string
  className?: string
  children: ReactNode
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const swipeStart = useRef<number | null>(null)
  useEffect(() => {
    const element = dialog.current
    const trigger = document.activeElement
    element?.showModal()
    heading.current?.focus()
    return () => {
      element?.close()
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus()
    }
  }, [])

  return <dialog ref={dialog} aria-label={title} className={`dialog ${className}`}
    onCancel={(event) => { event.preventDefault(); onClose() }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose() }}>
    <div className="dialog-content">
      <div className="pane-heading"
        onTouchStart={(event) => { if (className === 'sheet') swipeStart.current = event.touches[0].clientY }}
        onTouchCancel={() => { swipeStart.current = null }}
        onTouchEnd={(event) => {
          const start = swipeStart.current
          swipeStart.current = null
          if (start !== null && event.changedTouches[0].clientY - start > 60) onClose()
        }}>
        <h2 ref={heading} tabIndex={-1}>{title}</h2>
        <button className="icon-button" aria-label="Đóng" onClick={onClose}><Icon name="close" /></button></div>
      {children}
    </div>
  </dialog>
}

function NodeBranch({ id, ancestors }: { id: string; ancestors: string[] }) {
  const [open, setOpen] = useState(false)
  const query = useQuery({ ...getNodeOptions({ path: { node_id: id } }), enabled: open, retry: false })
  const node = query.data
  return <details onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>{node?.section || 'Xem đoạn nguồn'} {node?.pages.length ? `· tr. ${node.pages.join(', ')}` : ''}</summary>
    {open && (query.isError ? <p role="alert" className="error-text">Không tìm thấy đoạn này.</p> :
      node ? <><p>{node.text}</p>{node.children.filter((child) => ![...ancestors, id].includes(child))
        .map((child) => <NodeBranch key={child} id={child} ancestors={[...ancestors, id]} />)}</> :
        <p role="status">Đang tải đoạn nguồn…</p>)}
  </details>
}

export function SourceTree({ id, onClose }: { id: string; onClose: () => void }) {
  const query = useQuery({ ...getNodeOptions({ path: { node_id: id } }), retry: false })
  return <Dialog title="Các đoạn gốc của bản tóm tắt" onClose={onClose}>
    <div className="tree">
      {query.isError ? <p role="alert" className="error-text">Không tìm thấy đoạn này.</p> :
        query.data ? <><h3>{query.data.section}</h3><p>{query.data.text}</p>
          {query.data.children.filter((child) => child !== id)
            .map((child) => <NodeBranch key={child} id={child} ancestors={[id]} />)}</> :
          <p role="status">Đang tải cây nguồn…</p>}
    </div>
  </Dialog>
}

export type SourceSelection = { nodeId?: string; citation?: Citation }

export function Sources({ nodes, citations, selection, onClose, onPdf, onList, onTree, advanced, mobile }: {
  nodes: RetrievedNode[]
  citations: Citation[]
  selection: SourceSelection
  onClose: () => void
  onPdf: (citation: Citation) => void
  onList: () => void
  onTree: (id: string) => void
  advanced: boolean
  mobile: boolean
}) {
  const highlighted = useRef<HTMLElement>(null)
  const [showAll, setShowAll] = useState(false)
  const citation = selection.citation
  useEffect(() => {
    highlighted.current?.scrollIntoView({ block: 'nearest' })
  }, [selection.nodeId, citation])

  return <>
    {!mobile && <div className="pane-heading"><h2 tabIndex={-1}>Nguồn trong sổ tay</h2>
      <button className="icon-button" aria-label="Đóng ngăn nguồn" onClick={onClose}><Icon name="close" /></button></div>}
    <div className="source-tabs" aria-label="Nội dung nguồn">
      <button aria-pressed={!citation} onClick={onList}>Nguồn đã dùng{nodes.length > 0 && ` (${nodes.length})`}</button>
      <button aria-pressed={Boolean(citation)} disabled={!citation && !citations.length}
        onClick={() => { if (citations[0]) onPdf(citations[0]) }}>Trang PDF</button>
    </div>
    {citation ? <div className="pdf-view">
      <strong>{citation.section} · Trang {citation.page}</strong>
      <a className="button outline" href={pdfLink(citation)} target="_blank" rel="noreferrer">Mở trang {citation.page} <Icon name="diagonal" size={16} /></a>
      {citation.quote && <blockquote>{citation.quote}</blockquote>}
      {!mobile && <iframe title={`Sổ tay Sinh viên, trang ${citation.page}`} src={pdfLink(citation)} />}
    </div> : <div className="source-list">
      {!nodes.length && <div className="source-empty">
        <span><Icon name="book" size={24} /></span>
        <p>Nguồn sẽ hiện ở đây khi bạn đặt câu hỏi.</p>
      </div>}
      {nodes.map((node, index) => {
        const selected = node.node_id === selection.nodeId
        if (index >= 3 && !showAll && !selected) return null
        const links = citations.filter((item) => item.node_id === node.node_id)
        return <article key={node.node_id} ref={selected ? highlighted : undefined}
          className={`source-card layer-${Math.min(node.layer, 3)}${selected ? ' selected' : ''}`}>
          <div className="source-meta"><span className="cite">{index + 1}</span>
            <span className="layer-badge">{node.layer ? `Tóm tắt cấp ${node.layer}` : 'Đoạn gốc'}</span>
            {advanced && <span>Điểm {node.score.toFixed(2)}</span>}</div>
          <h3>{node.section}</h3>
          {!!node.pages.length && <p className="muted">Trang {node.pages.join(', ')}</p>}
          <details open={selected || undefined}><summary>Xem nội dung</summary><p>{node.text}</p></details>
          {links.map((item) => <button key={item.pdf_page} className="text-button" onClick={() => onPdf(item)}>Xem trang {item.page}</button>)}
          {node.layer > 0 && <button className="text-button" onClick={() => onTree(node.node_id)}>Xem cây nguồn</button>}
        </article>
      })}
      {nodes.length > 3 && <button className="button" onClick={() => setShowAll((value) => !value)}>{showAll ? 'Thu gọn' : 'Xem thêm'}</button>}
    </div>}
  </>
}


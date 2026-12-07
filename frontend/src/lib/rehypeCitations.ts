// Rehype plugin for answers: turns the model's [n] citation markers into links to
// "#cite-n", so AnswerText can show them as source buttons anywhere in the answer
// (paragraphs, lists, tables, bold text, and HTML the model wrote). It runs on the
// HTML tree after rehype-raw, so markdown and raw HTML are handled the same way.
// Code, math and link text are left as written.
import type { ElementContent, Parent, RootContent } from 'hast'

const MARKER = /\[(\d+)\]/g
const HREF = /^#cite-(\d+)$/
// A button inside link text would nest interactive elements; code and scripts keep their text.
const SKIP = new Set(['a', 'button', 'code', 'pre', 'script', 'style', 'textarea', 'kbd', 'samp'])

/** The source number a link made by rehypeCitations points to, or null for an ordinary link. */
export function citationNumber(href: string | undefined): string | null {
  return HREF.exec(href ?? '')?.[1] ?? null
}

export function rehypeCitations() {
  return (tree: Parent) => linkCitations(tree)
}

function linkCitations(parent: Parent) {
  parent.children = parent.children.flatMap((child): RootContent[] => {
    if (child.type === 'text') return splitMarkers(child.value) ?? [child]
    if (child.type === 'element' && !SKIP.has(child.tagName)) linkCitations(child)
    return [child]
  })
}

function splitMarkers(value: string): ElementContent[] | null {
  const parts: ElementContent[] = []
  let last = 0
  for (const match of value.matchAll(MARKER)) {
    if (match.index > last) parts.push({ type: 'text', value: value.slice(last, match.index) })
    parts.push({ type: 'element', tagName: 'a', properties: { href: `#cite-${match[1]}` }, children: [{ type: 'text', value: match[1] }] })
    last = match.index + match[0].length
  }
  if (!parts.length) return null
  if (last < value.length) parts.push({ type: 'text', value: value.slice(last) })
  return parts
}

// Remark plugin for answers: turns the model's [n] citation markers into links to
// "#cite-n", so AnswerText can show them as source buttons anywhere in the
// markdown (paragraphs, lists, tables, bold text). Code is left as written.
import type { Parent, PhrasingContent, Root, RootContent } from 'mdast'

const MARKER = /\[(\d+)\]/g
const HREF = /^#cite-(\d+)$/

/** The source number a link made by remarkCitations points to, or null for an ordinary link. */
export function citationNumber(href: string | undefined): string | null {
  return HREF.exec(href ?? '')?.[1] ?? null
}

export function remarkCitations() {
  return (tree: Root) => linkCitations(tree)
}

function linkCitations(parent: Parent) {
  parent.children = parent.children.flatMap((child): RootContent[] => {
    if (child.type === 'text') return splitMarkers(child.value) ?? [child]
    // A button inside link text would nest interactive elements, so links keep [n] as text.
    if ('children' in child && child.type !== 'link' && child.type !== 'linkReference') linkCitations(child)
    return [child]
  })
}

function splitMarkers(value: string): PhrasingContent[] | null {
  const parts: PhrasingContent[] = []
  let last = 0
  for (const match of value.matchAll(MARKER)) {
    if (match.index > last) parts.push({ type: 'text', value: value.slice(last, match.index) })
    parts.push({ type: 'link', url: `#cite-${match[1]}`, children: [{ type: 'text', value: match[1] }] })
    last = match.index + match[0].length
  }
  if (!parts.length) return null
  if (last < value.length) parts.push({ type: 'text', value: value.slice(last) })
  return parts
}

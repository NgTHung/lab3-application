// remark-math only knows $...$ and $$...$$, but models also write \(...\) and \[...\].
// Rewrite those outside code so they render as math too.
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g

export function normalizeMathDelimiters(text: string): string {
  if (!text.includes('\\(') && !text.includes('\\[')) return text
  return text.split(CODE).map((part, index) => index % 2 ? part : part
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, math: string) => `\n\n$$\n${math.trim()}\n$$\n\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, math: string) => `$${math.trim()}$`)).join('')
}

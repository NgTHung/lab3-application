// Text fixes applied to an answer before it is parsed as markdown.
// Code spans and fenced code are left untouched.
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g
const NUMBER = /^\s*\d+\s*$/
// \[ … \] with no \] inside, so one match never runs into the next formula.
const BLOCK_LINE = /^([ \t]*)\\\[((?:(?!\\\])[\s\S])+?)\\\][ \t]*$/gm
const BRACKETS = /\\\[((?:(?!\\\])[\s\S])+?)\\\]/g
const PARENS = /\\\(((?:(?!\\\))[\s\S])+?)\\\)/g
// Pandoc's rule for $…$: it is a formula only when the opening $ has no space
// after it and the closing $ has no space before it and no digit after it. Any
// other single $ ("$5", "$10.") is a dollar sign. Escapes and $$ pass through.
const DOLLARS = /\\[\s\S]|\$\$|\$(?=[^\s$])(?:(?:\\[\s\S]|[^$\\\n])*?[^\s\\])?\$(?!\d)|\$/g

/** `\[1\]` is an escaped citation, not a formula. */
function mathOrCitation(math: string, wrap: (math: string) => string): string {
  return NUMBER.test(math) ? `[${math.trim()}]` : wrap(math.trim())
}

function prepareText(text: string): string {
  return text
    // Runs before \( \) becomes $ $, so those always stay formulas.
    .replace(DOLLARS, (match) => match === '$' ? '\\$' : match)
    // remark-math only knows $ and $$. \[ \] alone on its lines is a block; anywhere
    // else (table cell, list item, mid-sentence) it stays inline so the layout holds.
    // The block keeps the line's indent so it stays inside a list item.
    .replace(BLOCK_LINE, (_, indent: string, math: string) => mathOrCitation(math, (m) =>
      [`${indent}$$`, ...m.split('\n').map((line) => indent + line.trim()), `${indent}$$`].join('\n')))
    .replace(BRACKETS, (_, math: string) => mathOrCitation(math, (m) => `$$${m}$$`))
    .replace(PARENS, (_, math: string) => `$${math.trim()}$`)
    // "[1]: https://…" would be a link definition and turn every [1] into that link.
    // Done last, so the \[1\] written here is not taken for math above.
    .replace(/^( {0,3})\[(\d+)\]:/gm, '$1\\[$2\\]:')
}

export function prepareMarkdown(text: string): string {
  return text.split(CODE).map((part, index) => index % 2 ? part : prepareText(part)).join('')
}

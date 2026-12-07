import { useEffect, useState } from 'react'
import type { Options } from 'react-markdown'

// KaTeX is most of the answer renderer's size and few answers have formulas, so
// it is only downloaded once an answer contains one. Until then the formula
// shows as its TeX source.
type Plugin = NonNullable<Options['rehypePlugins']>[number]

// After prepareMarkdown every formula is written with $ or $$.
const MATH = /(?<!\\)\$/

let katex: Plugin | undefined
let loading: Promise<Plugin> | undefined

export function loadMath(): Promise<Plugin> {
  loading ??= Promise.all([import('rehype-katex'), import('katex/dist/katex.min.css')])
    .then(([module]) => katex = module.default)
    // Let the next answer with a formula try again.
    .catch((error: unknown) => { loading = undefined; throw error })
  return loading
}

/** The KaTeX rehype plugin once `markdown` needs it and it has loaded. */
export function useMathPlugin(markdown: string): Plugin | undefined {
  const needed = MATH.test(markdown)
  const [, setLoaded] = useState(katex !== undefined)
  useEffect(() => {
    if (needed && !katex) loadMath().then(() => setLoaded(true), () => {})
  }, [needed])
  return needed ? katex : undefined
}

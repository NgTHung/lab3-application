import type { AskRequest } from '../client'

export type RetrievalMode = NonNullable<AskRequest['mode']>

export const retrievalModes = [
  { mode: 'raptor', label: 'RAPTOR' },
  { mode: 'flat', label: 'Chỉ đoạn gốc' },
  { mode: 'bm25', label: 'BM25' },
  { mode: 'hybrid', label: 'Hybrid (BM25 + ngữ nghĩa)' },
] as const satisfies readonly { mode: RetrievalMode; label: string }[]

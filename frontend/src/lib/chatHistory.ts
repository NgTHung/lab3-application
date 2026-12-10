import type { FeedbackRating } from '../Answer'
import type { AskRequest, AskResponse, RetrievedNode } from '../client'

const legacyHistoryKey = 'sotay-qa.history'
export const activeConversationKey = 'sotay-qa.active-conversation'
export const maxConversations = 50

export type TurnRequest = Omit<AskRequest, 'history'>
export type Turn = {
  id: string
  request: TurnRequest
  status: 'searching' | 'writing' | 'complete' | 'stopped' | 'error'
  result?: AskResponse
  rating?: FeedbackRating
  sources?: RetrievedNode[]
  text?: string
  error?: string
}

export type Conversation = { id: string; turns: Turn[] }
export type HistoryChange =
  | { type: 'append' | 'update'; conversationId: string; turn: Turn }
  | { type: 'rating'; conversationId: string; turnId: string; rating: FeedbackRating }
  | { type: 'clear' }

export function readLegacyHistory(): Conversation[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(legacyHistoryKey) ?? '[]')
    if (!Array.isArray(saved)) return []
    return saved.flatMap((entry: (Partial<Conversation> & Partial<Turn>) | null): Conversation[] => {
      if (typeof entry?.id !== 'string') return []
      if (Array.isArray(entry.turns)) {
        const turns = entry.turns.filter((turn) => typeof turn?.id === 'string' && turn.request?.question
          && (turn.status === 'stopped' || turn.status === 'error' || (turn.status === 'complete' && turn.result?.meta)))
        return turns.length ? [{ id: entry.id, turns }] : []
      }
      // The old format stored one completed answer per item without conversation IDs.
      if (!entry.request?.question || !entry.result?.meta) return []
      const { id, request, result, rating } = entry
      return [{ id, turns: [{ id, request, result, rating, status: 'complete' }] }]
    }).slice(0, maxConversations)
  } catch {
    return []
  }
}

export function removeLegacyHistory() {
  try {
    localStorage.removeItem(legacyHistoryKey)
  } catch { /* IndexedDB records the migration even when localStorage is inaccessible. */ }
}

export function readActiveConversation(): string | null {
  try {
    return sessionStorage.getItem(activeConversationKey)
  } catch {
    return null
  }
}

export function applyHistoryChange(history: Conversation[], change: HistoryChange): Conversation[] {
  if (change.type === 'clear') return []
  const { conversationId } = change
  const conversation = history.find((item) => item.id === conversationId)
  const turns = conversation?.turns ?? []
  if (change.type === 'rating') {
    if (!turns.some((turn) => turn.id === change.turnId && turn.result)) return history
    return history.map((item) => item.id === conversationId ? {
      ...item,
      turns: turns.map((turn) => turn.id === change.turnId ? { ...turn, rating: change.rating } : turn),
    } : item)
  }

  const existing = turns.find((turn) => turn.id === change.turn.id)
  // Terminal updates from another tab must not override a completed answer or recreate a cleared chat.
  if (change.type === 'update' && (!existing || existing.status === 'complete')) return history
  if (change.type === 'append' && existing) return history
  const nextTurns = change.type === 'append' ? [...turns, change.turn]
    : turns.map((turn) => turn.id === change.turn.id ? change.turn : turn)
  return [{ id: conversationId, turns: nextTurns }, ...history.filter((item) => item.id !== conversationId)].slice(0, maxConversations)
}

export function requestHistory(turns: Turn[]): AskRequest['history'] {
  // Match the API limits. The server applies its own token budget to these turns.
  return turns.flatMap(({ request, result }) => result && !result.refused && !result.meta.truncated ? [{
    question: request.question,
    answer: result.answer,
  }] : []).slice(-20).map(({ question, answer }) => ({
    question,
    answer: answer.length <= 8000 ? answer : Array.from(answer).slice(0, 8000).join(''),
  }))
}

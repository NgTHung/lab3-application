import type { FeedbackRating } from '../Answer'
import type { AskRequest, AskResponse, RetrievedNode } from '../client'

export const historyKey = 'sotay-qa.history'
export const activeConversationKey = 'sotay-qa.active-conversation'
const maxConversations = 50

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

export function readHistory(): Conversation[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(historyKey) ?? '[]')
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

export function readActiveConversation(): string | null {
  try {
    return sessionStorage.getItem(activeConversationKey)
  } catch {
    return null
  }
}

export function saveTurn(history: Conversation[], conversationId: string, turn: Turn): Conversation[] {
  const turns = history.find((item) => item.id === conversationId)?.turns ?? []
  const nextTurns = turns.some((item) => item.id === turn.id)
    ? turns.map((item) => item.id === turn.id ? turn : item)
    : [...turns, turn]
  return [{ id: conversationId, turns: nextTurns }, ...history.filter((item) => item.id !== conversationId)]
    .slice(0, maxConversations)
}

export function requestHistory(turns: Turn[]): AskRequest['history'] {
  // Match the API limits. The server applies its own token budget to these turns.
  return turns.flatMap(({ request, result }) => result ? [{
    question: request.question,
    answer: result.answer,
  }] : []).slice(-20).map(({ question, answer }) => ({
    question,
    answer: answer.length <= 8000 ? answer : Array.from(answer).slice(0, 8000).join(''),
  }))
}

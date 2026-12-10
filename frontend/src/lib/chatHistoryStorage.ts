import { applyHistoryChange, maxConversations, readLegacyHistory, removeLegacyHistory,
  type Conversation, type HistoryChange } from './chatHistory'

const storeName = 'conversations'
const orderKey = 0
type OrderRecord = { order: string[] }
type StoredHistory = { history: Conversation[]; migrated: boolean; evicted: number }
let database: Promise<IDBDatabase> | undefined

function openDatabase() {
  database ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('sotay-qa.history', 1)
    request.onupgradeneeded = () => request.result.createObjectStore(storeName)
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      const db = request.result
      db.onversionchange = () => {
        db.close()
        database = undefined
      }
      resolve(db)
    }
  }).catch((error) => {
    database = undefined
    throw error
  })
  return database
}

function transact(db: IDBDatabase, changes: HistoryChange[], evict: number): Promise<StoredHistory> {
  return new Promise((resolve, reject) => {
    // Reading and applying changes in one transaction serializes updates from different tabs.
    const transaction = db.transaction(storeName, 'readwrite')
    const store = transaction.objectStore(storeName)
    const request = store.getAll()
    let outcome: StoredHistory
    let failure: unknown
    transaction.oncomplete = () => resolve(outcome)
    transaction.onerror = (event) => {
      if (event.target instanceof IDBRequest) failure ??= event.target.error
    }
    transaction.onabort = () => reject(failure ?? transaction.error)
    request.onsuccess = () => {
      try {
        const records: (Conversation | OrderRecord)[] = request.result
        const order = records.find((record): record is OrderRecord => 'order' in record)
        const saved = new Map(records.flatMap((record) => 'id' in record ? [[record.id, record]] : []))
        const previous = order ? order.order.flatMap((id) => saved.get(id) ?? []) : readLegacyHistory()
        let history = changes.reduce(applyHistoryChange, previous)
        const protectedIds = new Set(changes.flatMap((change) => change.type === 'clear' ? [] : [change.conversationId]))
        const removed = new Set(history.slice(1).filter((item) => !protectedIds.has(item.id))
          .reverse().slice(0, evict).map((item) => item.id))
        if (removed.size) history = history.filter((item) => !removed.has(item.id))

        if (!order || history !== previous) {
          const retained = new Set(history.map((item) => item.id))
          for (const id of saved.keys()) {
            if (!retained.has(id)) store.delete(id)
          }
          for (const item of history) {
            if (saved.get(item.id) !== item) store.put(item, item.id)
          }
          store.put({ order: [...retained] }, orderKey)
        }
        outcome = { history, migrated: !order, evicted: removed.size }
      } catch (error) {
        failure = error
        transaction.abort()
      }
    }
  })
}

export async function syncStoredHistory(changes: HistoryChange[] = []): Promise<StoredHistory> {
  const db = await openDatabase()
  // On a quota error, retry atomically with progressively more of the oldest chats removed.
  for (let evict = 0; ; evict = evict ? evict * 2 : 1) {
    try {
      const stored = await transact(db, changes, evict)
      if (stored.migrated) removeLegacyHistory()
      return stored
    } catch (error) {
      if (evict >= maxConversations || !changes.length || !(error instanceof DOMException) || error.name !== 'QuotaExceededError') throw error
    }
  }
}

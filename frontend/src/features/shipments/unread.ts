/** How many of a shipment's messages from other people this browser has shown, to tell which conversations have
 * news. Kept in localStorage; without it every message counts as read. */
const KEY = 'parcelflow:messages-seen'

function read(): Record<string, number> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return typeof value === 'object' && value !== null ? (value as Record<string, number>) : {}
  } catch {
    return {}
  }
}

export function seenCount(shipmentId: string): number | undefined {
  return read()[shipmentId]
}

export function markSeen(shipmentId: string, count: number) {
  try {
    const all = read()
    if ((all[shipmentId] ?? -1) >= count) return
    all[shipmentId] = count
    localStorage.setItem(KEY, JSON.stringify(all))
    window.dispatchEvent(new Event(KEY))
  } catch {
    // Storage off: nothing is marked, nothing breaks.
  }
}

/** Messages not shown yet; a conversation never opened in this browser counts all of them. */
export function unread(shipmentId: string, total: number): number {
  return Math.max(0, total - (seenCount(shipmentId) ?? 0))
}

export const SEEN_EVENT = KEY

import type { ShipmentStatus } from '../../api/generated/model'

/** daisyUI badge per status: what needs attention stands out, what's done is calm. */
export const STATUS_BADGE: Record<ShipmentStatus, string> = {
  created: 'badge-ghost',
  in_warehouse: 'badge-info',
  assigned: 'badge-info',
  out_for_delivery: 'badge-warning',
  delivered: 'badge-success',
  failed: 'badge-error',
}

export function formatTime(iso: string, language: string): string {
  return new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(iso),
  )
}

/** An amount in minor units (centavos, cents) in the shipment's currency. */
export function money(minor: number, currency: string, language: string): string {
  return new Intl.NumberFormat(language, { style: 'currency', currency }).format(minor / 100)
}

/** What a typed amount like "12500" or "12500,50" is in minor units; null if it isn't one. */
export function toMinor(text: string): number | null {
  const match = /^(\d{1,9})(?:[.,](\d{1,2}))?$/.exec(text.trim())
  if (!match) return null
  const minor = Number(match[1]) * 100 + Number((match[2] ?? '0').padEnd(2, '0'))
  return minor > 0 ? minor : null
}

/** "09:00:00" → "09:00" */
export function hour(time: string): string {
  return time.slice(0, 5)
}

/** A delivery day such as "sáb 20 dic": read as a calendar date, never shifted by time zones. */
export function day(isoDate: string, language: string): string {
  return new Intl.DateTimeFormat(language, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  }).format(new Date(`${isoDate}T00:00:00Z`))
}

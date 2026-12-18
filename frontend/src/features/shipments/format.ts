import type { ShipmentStatus } from '../../api/generated/model'

/** daisyUI badge per status: what needs attention stands out, what's done is calm. */
export const STATUS_BADGE: Record<ShipmentStatus, string> = {
  created: 'badge-neutral',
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

/** "09:00:00" → "09:00" */
export function hour(time: string): string {
  return time.slice(0, 5)
}

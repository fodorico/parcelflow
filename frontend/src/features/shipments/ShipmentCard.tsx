import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { ShipmentRead } from '../../api/generated/model'
import { day, hour, money } from './format'
import { Conversation } from './Conversation'
import { History } from './History'
import { StatusBadge } from './StatusBadge'
import { SEEN_EVENT, unread } from './unread'

/** One shipment: who and where, its status, the actions this role can take and its history. */
export function ShipmentCard({
  shipment,
  actions,
  heading,
}: {
  shipment: ShipmentRead
  actions?: ReactNode
  heading?: string
}) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const [talking, setTalking] = useState(false)
  const news = useUnread(shipment.id, shipment.messages_from_others ?? 0)
  return (
    <article className="card border border-base-300 bg-base-100">
      <div className="card-body gap-2 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="font-semibold">
              {heading ? `${heading} · ` : ''}
              {shipment.recipient}
            </h3>
            <p className="text-sm text-base-content/80">
              {shipment.address}, {shipment.district} · {shipment.tracking_code}
            </p>
            <p className="text-sm text-base-content/80">
              {t('shipments.window', {
                start: hour(shipment.window_start),
                end: hour(shipment.window_end),
              })}{' '}
              · {t('shipments.packages', { count: shipment.packages })}
            </p>
            {shipment.delivery_date ? (
              <p className="text-sm text-base-content/80">
                {t('shipments.deliveryDate', { date: day(shipment.delivery_date, i18n.language) })}
              </p>
            ) : null}
            <Requirements shipment={shipment} />
            {shipment.stops_before != null ? (
              <p className="text-sm font-medium">
                {shipment.stops_before === 0
                  ? t('track.next')
                  : t('track.before', { count: shipment.stops_before })}
              </p>
            ) : null}
            {shipment.notes ? <p className="text-sm">{shipment.notes}</p> : null}
            {shipment.cod_minor ? (
              <p className="text-sm font-medium">
                {t('shipments.cod', {
                  amount: money(shipment.cod_minor, shipment.currency, i18n.language),
                })}
              </p>
            ) : null}
            {shipment.vehicle_slot ? (
              <p className="text-sm">{t('shipments.slot', { slot: shipment.vehicle_slot })}</p>
            ) : null}
            {shipment.rating != null ? (
              <p className="text-sm">
                {t('shipments.rating.given', { count: shipment.rating })}
                {shipment.rating_comment ? ` · “${shipment.rating_comment}”` : ''}
              </p>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-1">
            {shipment.urgent ? (
              <span className="badge badge-warning whitespace-nowrap">{t('shipments.urgent')}</span>
            ) : null}
            {shipment.kind === 'pickup' ? (
              <span className="badge badge-outline whitespace-nowrap">
                {t(shipment.return_of_id ? 'shipments.kind.return' : 'shipments.kind.pickup')}
              </span>
            ) : null}
            <StatusBadge status={shipment.status} />
          </div>
        </div>
        {actions ? <div className="flex flex-wrap items-end gap-2">{actions}</div> : null}
        <div className="flex flex-wrap gap-1">
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            aria-expanded={open}
            onClick={() => {
              setOpen(!open)
            }}
          >
            {open ? t('shipments.hideHistory') : t('shipments.showHistory')}
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            aria-expanded={talking}
            onClick={() => {
              setTalking(!talking)
            }}
          >
            {talking
              ? t('messages.hide')
              : t('messages.show', { count: shipment.message_count ?? 0 })}
            {!talking && news > 0 ? (
              <span className="badge badge-primary badge-sm">
                {t('messages.unread', { count: news })}
              </span>
            ) : null}
          </button>
        </div>
        {open ? <History shipment={shipment} /> : null}
        {talking ? <Conversation shipment={shipment} /> : null}
      </div>
    </article>
  )
}

/** Messages of the shipment not shown in this browser yet; updates when any conversation is read. */
function useUnread(shipmentId: string, total: number): number {
  const [, setTick] = useState(0)
  useEffect(() => {
    const bump = () => {
      setTick((n) => n + 1)
    }
    window.addEventListener(SEEN_EVENT, bump)
    return () => {
      window.removeEventListener(SEEN_EVENT, bump)
    }
  }, [])
  return unread(shipmentId, total)
}

/** What the courier must collect to close the delivery, as one line. */
function Requirements({ shipment }: { shipment: ShipmentRead }) {
  const { t } = useTranslation()
  const needs = [
    shipment.requires_photo ? t('shipments.requires.photo') : null,
    shipment.requires_signature ? t('shipments.requires.signature') : null,
    shipment.requires_adult ? t('shipments.requires.adult') : null,
  ].filter((need) => need !== null)
  if (needs.length === 0) return null
  return <p className="text-sm">{t('shipments.requires.line', { needs: needs.join(', ') })}</p>
}

import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { ShipmentRead } from '../../api/generated/model'
import { hour } from './format'
import { History } from './History'
import { StatusBadge } from './StatusBadge'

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
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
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
            {shipment.notes ? <p className="text-sm">{shipment.notes}</p> : null}
          </div>
          <StatusBadge status={shipment.status} />
        </div>
        {actions ? <div className="flex flex-wrap items-end gap-2">{actions}</div> : null}
        <button
          type="button"
          className="btn btn-ghost btn-sm self-start"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open)
          }}
        >
          {open ? t('shipments.hideHistory') : t('shipments.showHistory')}
        </button>
        {open ? <History shipment={shipment} /> : null}
      </div>
    </article>
  )
}

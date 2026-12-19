import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { rateShipment } from '../../api/generated/api'
import type { ShipmentRead } from '../../api/generated/model'
import type { useShipmentChange } from './useShipments'

/** What only the customer does with a shipment: pass on its PIN, and rate it once delivered. */
export function CustomerExtras({
  shipment,
  change,
}: {
  shipment: ShipmentRead
  change: ReturnType<typeof useShipmentChange>
}) {
  const { t } = useTranslation()
  if (shipment.status === 'delivered') return <RateForm shipment={shipment} change={change} />
  if (!shipment.delivery_pin || shipment.status === 'failed') return null
  return (
    <p className="text-sm">
      {t('shipments.customer.pin')}{' '}
      <strong className="font-mono text-base tracking-widest">{shipment.delivery_pin}</strong>
      <span className="text-base-content/80"> · {t('shipments.customer.pinHint')}</span>
    </p>
  )
}

function RateForm({
  shipment,
  change,
}: {
  shipment: ShipmentRead
  change: ReturnType<typeof useShipmentChange>
}) {
  const { t } = useTranslation()
  const commentId = useId()
  const [editing, setEditing] = useState(shipment.rating == null)
  const [stars, setStars] = useState(shipment.rating ?? 0)
  const [comment, setComment] = useState(shipment.rating_comment ?? '')
  if (!editing) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <button
          type="button"
          className="btn btn-ghost btn-xs"
          onClick={() => {
            setEditing(true)
          }}
        >
          {t('shipments.rating.change')}
        </button>
      </div>
    )
  }
  return (
    <form
      className="flex w-full flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        if (stars < 1) return
        const text = comment.trim()
        change.mutate(
          () => rateShipment(shipment.id, { stars, ...(text ? { comment: text } : {}) }),
          {
            onSuccess: () => {
              setEditing(false)
            },
          },
        )
      }}
    >
      <fieldset className="flex flex-wrap items-center gap-1">
        <legend className="mb-1 text-sm font-medium">{t('shipments.rating.question')}</legend>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            className={`btn btn-sm ${n <= stars ? 'btn-warning' : 'btn-outline'}`}
            aria-pressed={n === stars}
            aria-label={t('shipments.rating.stars', { count: n })}
            onClick={() => {
              setStars(n)
            }}
          >
            ★
          </button>
        ))}
      </fieldset>
      <label htmlFor={commentId} className="text-sm font-medium">
        {t('shipments.rating.comment')}
      </label>
      <textarea
        id={commentId}
        className="textarea textarea-sm"
        maxLength={500}
        value={comment}
        onChange={(event) => {
          setComment(event.target.value)
        }}
      />
      <div className="flex gap-2">
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={change.isPending || stars < 1}
        >
          {t('shipments.rating.save')}
        </button>
      </div>
    </form>
  )
}

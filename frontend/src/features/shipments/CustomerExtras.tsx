import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  rateShipment,
  requestReturn,
  rescheduleShipment,
  updateInstructions,
} from '../../api/generated/api'
import type { ShipmentRead } from '../../api/generated/model'
import type { useShipmentChange } from './useShipments'

type Change = ReturnType<typeof useShipmentChange>

/**
 * What only the customer does with a shipment: pass on its PIN, change the delivery instructions
 * until it's delivered, ask for another visit after a failed one, and rate it once delivered.
 */
export function CustomerExtras({
  shipment,
  change,
  returning = false,
}: {
  shipment: ShipmentRead
  change: Change
  /** A return of this delivery is already on its way. */
  returning?: boolean
}) {
  const { t } = useTranslation()
  if (shipment.status === 'delivered') {
    return (
      <div className="flex w-full flex-col gap-2">
        <RateForm shipment={shipment} change={change} />
        {shipment.kind !== 'pickup' ? (
          returning ? (
            <p className="text-sm text-base-content/80">{t('shipments.returns.requested')}</p>
          ) : (
            <ReturnForm shipment={shipment} change={change} />
          )
        ) : null}
      </div>
    )
  }
  return (
    <div className="flex w-full flex-col gap-2">
      {shipment.delivery_pin && shipment.status !== 'failed' ? (
        <p className="text-sm">
          {t('shipments.customer.pin')}{' '}
          <strong className="font-mono text-base tracking-widest">{shipment.delivery_pin}</strong>
          <span className="text-base-content/80"> · {t('shipments.customer.pinHint')}</span>
        </p>
      ) : null}
      {shipment.status === 'failed' ? (
        <RescheduleForm shipment={shipment} change={change} />
      ) : (
        <InstructionsForm shipment={shipment} change={change} />
      )}
    </div>
  )
}

function InstructionsForm({ shipment, change }: { shipment: ShipmentRead; change: Change }) {
  const { t } = useTranslation()
  const id = useId()
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(shipment.notes ?? '')
  if (!editing) {
    return (
      <div>
        <button
          type="button"
          className="btn btn-ghost btn-xs"
          onClick={() => {
            setText(shipment.notes ?? '')
            setEditing(true)
          }}
        >
          {t(shipment.notes ? 'shipments.instructions.edit' : 'shipments.instructions.add')}
        </button>
      </div>
    )
  }
  return (
    <form
      className="flex w-full flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        const notes = text.trim() || null
        change.mutate(() => updateInstructions(shipment.id, { notes }), {
          onSuccess: () => {
            setEditing(false)
          },
        })
      }}
    >
      <label htmlFor={id} className="text-sm font-medium">
        {t('shipments.instructions.title')}
      </label>
      <p className="text-sm text-base-content/80">{t('shipments.instructions.hint')}</p>
      <textarea
        id={id}
        className="textarea textarea-sm"
        maxLength={500}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
        }}
      />
      <div className="flex gap-2">
        <button type="submit" className="btn btn-primary btn-sm" disabled={change.isPending}>
          {t('shipments.instructions.save')}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setEditing(false)
          }}
        >
          {t('shipments.instructions.cancel')}
        </button>
      </div>
    </form>
  )
}

function RescheduleForm({ shipment, change }: { shipment: ShipmentRead; change: Change }) {
  const { t } = useTranslation()
  const startId = useId()
  const endId = useId()
  const notesId = useId()
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState(shipment.window_start.slice(0, 5))
  const [end, setEnd] = useState(shipment.window_end.slice(0, 5))
  const [notes, setNotes] = useState(shipment.notes ?? '')
  if (!open) {
    return (
      <div>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={() => {
            setOpen(true)
          }}
        >
          {t('shipments.reschedule.open')}
        </button>
      </div>
    )
  }
  const inOrder = start !== '' && end !== '' && start < end
  return (
    <form
      className="flex w-full flex-col gap-2"
      aria-label={t('shipments.reschedule.title')}
      onSubmit={(event) => {
        event.preventDefault()
        if (!inOrder) return
        const text = notes.trim()
        change.mutate(
          () =>
            rescheduleShipment(shipment.id, {
              window_start: start,
              window_end: end,
              ...(text ? { notes: text } : {}),
            }),
          {
            onSuccess: () => {
              setOpen(false)
            },
          },
        )
      }}
    >
      <p className="text-sm font-medium">{t('shipments.reschedule.title')}</p>
      <p className="text-sm text-base-content/80">{t('shipments.reschedule.hint')}</p>
      <div className="flex flex-wrap gap-2">
        <label htmlFor={startId} className="flex flex-col text-sm">
          {t('shipments.fields.windowStart')}
          <input
            id={startId}
            type="time"
            className="input input-sm"
            value={start}
            onChange={(event) => {
              setStart(event.target.value)
            }}
          />
        </label>
        <label htmlFor={endId} className="flex flex-col text-sm">
          {t('shipments.fields.windowEnd')}
          <input
            id={endId}
            type="time"
            className="input input-sm"
            value={end}
            onChange={(event) => {
              setEnd(event.target.value)
            }}
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        {(['reception', 'neighbor'] as const).map((key) => (
          <button
            key={key}
            type="button"
            className="btn btn-outline btn-xs"
            onClick={() => {
              setNotes(t(`shipments.reschedule.${key}`))
            }}
          >
            {t(`shipments.reschedule.${key}`)}
          </button>
        ))}
      </div>
      <label htmlFor={notesId} className="text-sm font-medium">
        {t('shipments.instructions.title')}
      </label>
      <textarea
        id={notesId}
        className="textarea textarea-sm"
        maxLength={500}
        value={notes}
        onChange={(event) => {
          setNotes(event.target.value)
        }}
      />
      <div className="flex gap-2">
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={change.isPending || !inOrder}
        >
          {t('shipments.reschedule.save')}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setOpen(false)
          }}
        >
          {t('shipments.reschedule.cancel')}
        </button>
      </div>
    </form>
  )
}

function RateForm({ shipment, change }: { shipment: ShipmentRead; change: Change }) {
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

/** Asks for a delivered package to be collected back from the recipient, at the hours given. */
function ReturnForm({ shipment, change }: { shipment: ShipmentRead; change: Change }) {
  const { t } = useTranslation()
  const startId = useId()
  const endId = useId()
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState('09:00')
  const [end, setEnd] = useState('18:00')
  if (!open) {
    return (
      <div>
        <button
          type="button"
          className="btn btn-outline btn-sm"
          onClick={() => {
            setOpen(true)
          }}
        >
          {t('shipments.returns.open')}
        </button>
      </div>
    )
  }
  const inOrder = start !== '' && end !== '' && start < end
  return (
    <form
      className="flex w-full flex-col gap-2"
      aria-label={t('shipments.returns.title')}
      onSubmit={(event) => {
        event.preventDefault()
        if (!inOrder) return
        change.mutate(() => requestReturn(shipment.id, { window_start: start, window_end: end }), {
          onSuccess: () => {
            setOpen(false)
          },
        })
      }}
    >
      <p className="text-sm font-medium">{t('shipments.returns.title')}</p>
      <p className="text-sm text-base-content/80">{t('shipments.returns.hint')}</p>
      <div className="flex flex-wrap gap-2">
        <label htmlFor={startId} className="flex flex-col text-sm">
          {t('shipments.fields.windowStart')}
          <input
            id={startId}
            type="time"
            className="input input-sm"
            value={start}
            onChange={(event) => {
              setStart(event.target.value)
            }}
          />
        </label>
        <label htmlFor={endId} className="flex flex-col text-sm">
          {t('shipments.fields.windowEnd')}
          <input
            id={endId}
            type="time"
            className="input input-sm"
            value={end}
            onChange={(event) => {
              setEnd(event.target.value)
            }}
          />
        </label>
      </div>
      {inOrder ? null : (
        <p className="text-sm text-error-readable">{t('validation.windowOrder')}</p>
      )}
      <div className="flex gap-2">
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={!inOrder || change.isPending}
        >
          {t('shipments.returns.submit')}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setOpen(false)
          }}
        >
          {t('shipments.cancel')}
        </button>
      </div>
    </form>
  )
}

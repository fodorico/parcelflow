import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  recordCourierAction,
  undoCourierAction,
  updateLoad,
  uploadProof,
} from '../../api/generated/api'
import { FailureReason, type PaymentMethod, type ShipmentRead } from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { ShipmentCard } from './ShipmentCard'
import { CourierShift } from './Shifts'
import { useShipmentChange, useShipments } from './useShipments'

type Change = ReturnType<typeof useShipmentChange>

function act(shipmentId: string, body: Parameters<typeof recordCourierAction>[1]) {
  return recordCourierAction(shipmentId, body)
}

/** The courier's route in stop order, with what they can do at each stop. */
export function CourierWorkspace() {
  const { t } = useTranslation()
  const shipments = useShipments()
  const change = useShipmentChange()
  const route = shipments.data ?? []
  const left = route.filter((s) => s.status !== 'delivered').length
  const toLoad = route.filter((s) => s.status === 'assigned')
  const loaded = toLoad.filter((s) => s.loaded_at).length
  return (
    <section className="flex flex-col gap-3" aria-labelledby="courier-route">
      <div>
        <h2 id="courier-route" className="text-xl font-semibold">
          {t('shipments.courier.title')}
        </h2>
        <p className="text-base-content/80">{t('shipments.courier.left', { count: left })}</p>
        <button
          type="button"
          className="btn btn-outline btn-sm mt-2 print:hidden"
          onClick={() => {
            window.print()
          }}
        >
          {t('shipments.courier.print')}
        </button>
        {toLoad.length > 0 ? (
          <p className="text-base-content/80">
            {t('shipments.courier.loaded', { loaded, total: toLoad.length })}
          </p>
        ) : null}
      </div>
      <div className="print:hidden">
        <CourierShift />
      </div>
      <ErrorAlert error={change.error ?? shipments.error} />
      {shipments.data?.length === 0 ? (
        <p className="text-base-content/80">{t('shipments.courier.empty')}</p>
      ) : null}
      {route.map((shipment) => (
        <ShipmentCard
          key={shipment.id}
          shipment={shipment}
          heading={t('shipments.courier.stop', { stop: shipment.stop })}
          actions={<StopActions shipment={shipment} change={change} />}
        />
      ))}
    </section>
  )
}

function StopActions({ shipment, change }: { shipment: ShipmentRead; change: Change }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<'deliver' | 'fail' | null>(null)
  const id = shipment.id
  const last = shipment.history.at(-1)
  const busy = change.isPending
  switch (shipment.status) {
    case 'assigned':
      return (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={busy}
            onClick={() => {
              change.mutate(() => act(id, { id: crypto.randomUUID(), action: 'start' }))
            }}
          >
            {t('shipments.courier.start')}
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            aria-pressed={Boolean(shipment.loaded_at)}
            disabled={busy}
            onClick={() => {
              change.mutate(() => updateLoad(id, { loaded: !shipment.loaded_at }))
            }}
          >
            {shipment.loaded_at ? t('shipments.courier.unload') : t('shipments.courier.load')}
          </button>
        </div>
      )
    case 'out_for_delivery':
      if (mode === 'deliver') {
        return (
          <DeliverForm
            busy={busy}
            pinRequired={shipment.pin_required ?? false}
            cashOnDelivery={shipment.cod_minor != null}
            photoRequired={shipment.requires_photo ?? false}
            signatureRequired={shipment.requires_signature ?? false}
            adultRequired={shipment.requires_adult ?? false}
            onCancel={() => {
              setMode(null)
            }}
            onDeliver={(receivedBy, photo, pin, payment, adultChecked) => {
              change.mutate(async () => {
                const eventId = crypto.randomUUID()
                await act(id, {
                  id: eventId,
                  action: 'deliver',
                  received_by: receivedBy,
                  ...(pin ? { pin } : {}),
                  ...(payment ? { payment_method: payment } : {}),
                  ...(adultChecked ? { adult_checked: true } : {}),
                })
                if (photo) {
                  await uploadProof(id, eventId, 'photo', photo, {
                    headers: { 'Content-Type': photo.type || 'application/octet-stream' },
                  })
                }
              })
            }}
          />
        )
      }
      if (mode === 'fail') {
        return (
          <FailForm
            busy={busy}
            onCancel={() => {
              setMode(null)
            }}
            onFail={(reason) => {
              change.mutate(() => act(id, { id: crypto.randomUUID(), action: 'fail', reason }))
            }}
          />
        )
      }
      return (
        <>
          <button
            type="button"
            className="btn btn-success btn-sm"
            onClick={() => {
              setMode('deliver')
            }}
          >
            {t(
              shipment.kind === 'pickup'
                ? 'shipments.courier.collect'
                : 'shipments.courier.deliver',
            )}
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => {
              setMode('fail')
            }}
          >
            {t('shipments.courier.fail')}
          </button>
        </>
      )
    case 'delivered':
    case 'failed':
      return (
        <>
          {shipment.status === 'failed' ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy}
              onClick={() => {
                change.mutate(() => act(id, { id: crypto.randomUUID(), action: 'retry' }))
              }}
            >
              {t('shipments.courier.retry')}
            </button>
          ) : null}
          {last ? (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => {
                change.mutate(() => undoCourierAction(id, last.id))
              }}
            >
              {t('shipments.courier.undo')}
            </button>
          ) : null}
        </>
      )
    default:
      return null
  }
}

function DeliverForm({
  busy,
  pinRequired,
  cashOnDelivery,
  photoRequired,
  signatureRequired,
  adultRequired,
  onDeliver,
  onCancel,
}: {
  busy: boolean
  pinRequired: boolean
  cashOnDelivery: boolean
  photoRequired: boolean
  signatureRequired: boolean
  adultRequired: boolean
  onDeliver: (
    receivedBy: string,
    photo: File | null,
    pin: string | null,
    payment: PaymentMethod | null,
    adultChecked: boolean,
  ) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const nameId = useId()
  const photoId = useId()
  const pinId = useId()
  const [name, setName] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [pin, setPin] = useState('')
  const paymentId = useId()
  const [payment, setPayment] = useState<PaymentMethod | ''>('')
  const [adult, setAdult] = useState(false)
  const ready =
    name.trim() !== '' &&
    (!pinRequired || /^[0-9]{4}$/.test(pin)) &&
    (!cashOnDelivery || payment !== '') &&
    (!photoRequired || photo !== null) &&
    (!adultRequired || adult) &&
    // The web takes no signature: a delivery that needs one is closed from the app.
    !signatureRequired
  return (
    <form
      className="flex w-full flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        if (ready) {
          onDeliver(
            name.trim(),
            photo,
            pinRequired ? pin : null,
            cashOnDelivery && payment !== '' ? payment : null,
            adultRequired && adult,
          )
        }
      }}
    >
      <div className="flex flex-col gap-1">
        <label htmlFor={nameId} className="text-sm font-medium">
          {t('shipments.courier.receivedBy')}
        </label>
        <input
          id={nameId}
          className="input input-sm"
          required
          maxLength={120}
          value={name}
          onChange={(event) => {
            setName(event.target.value)
          }}
        />
      </div>
      {pinRequired ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={pinId} className="text-sm font-medium">
            {t('shipments.courier.pin')}
          </label>
          <input
            id={pinId}
            className="input input-sm w-24"
            required
            inputMode="numeric"
            autoComplete="off"
            pattern="[0-9]{4}"
            maxLength={4}
            value={pin}
            onChange={(event) => {
              setPin(event.target.value.replace(/[^0-9]/g, ''))
            }}
          />
        </div>
      ) : null}
      {cashOnDelivery ? (
        <div className="flex flex-col gap-1">
          <label htmlFor={paymentId} className="text-sm font-medium">
            {t('shipments.courier.payment')}
          </label>
          <select
            id={paymentId}
            className="select select-sm"
            required
            value={payment}
            onChange={(event) => {
              setPayment(event.target.value as PaymentMethod | '')
            }}
          >
            <option value="">{t('shipments.courier.paymentPick')}</option>
            <option value="cash">{t('shipments.payment.cash')}</option>
            <option value="transfer">{t('shipments.payment.transfer')}</option>
          </select>
        </div>
      ) : null}
      <div className="flex flex-col gap-1">
        <label htmlFor={photoId} className="text-sm font-medium">
          {t(photoRequired ? 'shipments.courier.photoRequired' : 'shipments.courier.photo')}
        </label>
        <input
          id={photoId}
          type="file"
          accept="image/jpeg,image/png"
          capture="environment"
          className="file-input file-input-sm"
          onChange={(event) => {
            setPhoto(event.target.files?.[0] ?? null)
          }}
        />
      </div>
      {adultRequired ? (
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="checkbox checkbox-sm"
            checked={adult}
            onChange={(event) => {
              setAdult(event.target.checked)
            }}
          />
          {t('shipments.courier.adultChecked')}
        </label>
      ) : null}
      {signatureRequired ? (
        <p className="w-full text-sm text-base-content/80">
          {t('shipments.courier.signatureInApp')}
        </p>
      ) : null}
      <button type="submit" className="btn btn-success btn-sm" disabled={busy || !ready}>
        {t('shipments.courier.confirmDelivery')}
      </button>
      <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>
        {t('shipments.cancel')}
      </button>
    </form>
  )
}

function FailForm({
  busy,
  onFail,
  onCancel,
}: {
  busy: boolean
  onFail: (reason: FailureReason) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const reasonId = useId()
  const [reason, setReason] = useState<FailureReason>(FailureReason.nobody_home)
  return (
    <form
      className="flex w-full flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        onFail(reason)
      }}
    >
      <div className="flex flex-col gap-1">
        <label htmlFor={reasonId} className="text-sm font-medium">
          {t('shipments.courier.reason')}
        </label>
        <select
          id={reasonId}
          className="select select-sm"
          value={reason}
          onChange={(event) => {
            setReason(event.target.value as FailureReason)
          }}
        >
          {Object.values(FailureReason).map((value) => (
            <option key={value} value={value}>
              {t(`shipments.reasons.${value}`)}
            </option>
          ))}
        </select>
      </div>
      <button type="submit" className="btn btn-error btn-sm" disabled={busy}>
        {t('shipments.courier.confirmFailure')}
      </button>
      <button type="button" className="btn btn-ghost btn-sm" onClick={onCancel}>
        {t('shipments.cancel')}
      </button>
    </form>
  )
}

import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import {
  endShift,
  getListShiftsQueryKey,
  getListUsersQueryKey,
  setCourierCosts,
  startShift,
  useListShifts,
} from '../../api/generated/api'
import type { ShiftRead, UserRead } from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { money, toMinor } from './format'
import { useShipmentChange } from './useShipments'

/** "6 h 20 min" */
function duration(minutes: number): string {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h > 0 ? `${String(h)} h ${String(m)} min` : `${String(m)} min`
}

/** What a shift came to, in one line: time, kilometers, deliveries and cost per delivery. */
export function ShiftLine({ shift }: { shift: ShiftRead }) {
  const { t, i18n } = useTranslation()
  const parts = [
    duration(shift.minutes),
    shift.km != null ? t('shifts.km', { count: shift.km }) : null,
    t('shifts.delivered', { count: shift.delivered }),
    shift.cost_per_delivery_minor != null
      ? t('shifts.perDelivery', {
          amount: money(shift.cost_per_delivery_minor, shift.currency, i18n.language),
        })
      : null,
  ].filter((p) => p !== null)
  return (
    <p className="text-sm">
      {shift.ended_at ? t('shifts.ended') : t('shifts.working')}: {parts.join(' · ')}
    </p>
  )
}

function odometer(text: string): number | null {
  const value = text.trim()
  return /^\d{1,7}$/.test(value) ? Number(value) : null
}

/** The courier starts and ends their day, with the odometer if they want. */
export function CourierShift() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const shifts = useListShifts(undefined, { query: { refetchInterval: 60_000 } })
  const change = useShipmentChange()
  const kmId = useId()
  const [km, setKm] = useState('')
  const list = shifts.data ?? []
  const open = list.find((s) => !s.ended_at)
  const last = list.at(-1)
  const busy = change.isPending

  function done() {
    setKm('')
    void queryClient.invalidateQueries({ queryKey: getListShiftsQueryKey() })
  }

  return (
    <section
      className="flex flex-col gap-2 rounded-box border border-base-300 bg-base-100 p-3"
      aria-labelledby="courier-shift"
    >
      <h3 id="courier-shift" className="font-semibold">
        {t('shifts.title')}
      </h3>
      {last ? <ShiftLine shift={last} /> : null}
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          const reading = odometer(km)
          change.mutate(
            () =>
              open
                ? endShift(open.id, { odometer_km: reading })
                : startShift({ id: crypto.randomUUID(), odometer_km: reading }),
            { onSuccess: done },
          )
        }}
      >
        <label className="flex flex-col gap-1" htmlFor={kmId}>
          <span className="text-sm">{t('shifts.odometer')}</span>
          <input
            id={kmId}
            className="input input-bordered w-40"
            inputMode="numeric"
            value={km}
            onChange={(e) => {
              setKm(e.target.value)
            }}
          />
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {open ? t('shifts.end') : t('shifts.start')}
        </button>
      </form>
      <ErrorAlert error={change.error ?? shifts.error} />
    </section>
  )
}

/** The admin sets what an hour and a kilometer of a courier cost. */
export function CourierCosts({ courier }: { courier: UserRead }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const change = useShipmentChange()
  const hourId = useId()
  const kmId = useId()
  const show = (minor: number | null | undefined) => (minor != null ? String(minor / 100) : '')
  const [hour, setHour] = useState(show(courier.cost_per_hour_minor))
  const [km, setKm] = useState(show(courier.cost_per_km_minor))
  return (
    <form
      className="mt-2 flex flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        change.mutate(
          () =>
            setCourierCosts(courier.id, {
              cost_per_hour_minor: toMinor(hour),
              cost_per_km_minor: toMinor(km),
            }),
          {
            onSuccess: () => {
              void queryClient.invalidateQueries({ queryKey: getListUsersQueryKey() })
              void queryClient.invalidateQueries({ queryKey: getListShiftsQueryKey() })
            },
          },
        )
      }}
    >
      <label className="flex flex-col gap-1" htmlFor={hourId}>
        <span className="text-xs">{t('shifts.perHour', { name: courier.full_name })}</span>
        <input
          id={hourId}
          className="input input-bordered input-sm w-28"
          inputMode="decimal"
          value={hour}
          onChange={(e) => {
            setHour(e.target.value)
          }}
        />
      </label>
      <label className="flex flex-col gap-1" htmlFor={kmId}>
        <span className="text-xs">{t('shifts.perKm', { name: courier.full_name })}</span>
        <input
          id={kmId}
          className="input input-bordered input-sm w-28"
          inputMode="decimal"
          value={km}
          onChange={(e) => {
            setKm(e.target.value)
          }}
        />
      </label>
      <button type="submit" className="btn btn-outline btn-sm" disabled={change.isPending}>
        {t('shifts.saveCosts')}
      </button>
      <ErrorAlert error={change.error} />
    </form>
  )
}

/** Today's shifts of one courier, for the admin's fleet card. */
export function CourierShifts({ shifts }: { shifts: ShiftRead[] }) {
  return (
    <>
      {shifts.map((shift) => (
        <ShiftLine key={shift.id} shift={shift} />
      ))}
    </>
  )
}

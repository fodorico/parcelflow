import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { money } from './format'
import {
  assignShipment,
  optimizeRoute,
  receiveShipment,
  returnShipment,
  useListShifts,
  useListUsers,
} from '../../api/generated/api'
import type {
  RouteOptimizationRead,
  ShipmentRead,
  ShipmentStatus,
  UserRead,
} from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { ShipmentCard } from './ShipmentCard'
import { Zones } from './Zones'
import { Privacy } from './Privacy'
import { CourierCosts, CourierShifts } from './Shifts'
import { useShipmentChange, useShipments } from './useShipments'

type Change = ReturnType<typeof useShipmentChange>

const TABS = {
  toReceive: ['created'],
  warehouse: ['in_warehouse'],
  onTheRoad: ['assigned', 'out_for_delivery'],
  failed: ['failed'],
  delivered: ['delivered'],
} as const satisfies Record<string, readonly ShipmentStatus[]>
type Tab = keyof typeof TABS

/** Packages on a courier's route that aren't delivered yet, as the API counts them. */
function load(courier: UserRead, shipments: ShipmentRead[]): number {
  return shipments
    .filter((s) => s.courier_id === courier.id && s.status !== 'delivered')
    .reduce((sum, s) => sum + s.packages, 0)
}

/** The country's shipments by stage, the fleet's load, and receiving, assigning and returning. */
export function AdminWorkspace({ admin }: { admin: UserRead }) {
  const { t } = useTranslation()
  const shipments = useShipments()
  const change = useShipmentChange()
  const users = useListUsers({ role: 'courier' }, { query: { refetchInterval: 60_000 } })
  const couriers = (users.data ?? []).filter(
    (u) => u.is_active && u.country_code === admin.country_code,
  )
  const shifts = useListShifts(undefined, { query: { refetchInterval: 60_000 } })
  const [tab, setTab] = useState<Tab>('toReceive')
  const all = shipments.data ?? []
  const shown = all.filter((s) => (TABS[tab] as readonly ShipmentStatus[]).includes(s.status))
  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-3" aria-labelledby="admin-fleet">
        <h2 id="admin-fleet" className="text-xl font-semibold">
          {t('shipments.admin.fleet')}
        </h2>
        {couriers.length === 0 ? (
          <p className="text-base-content/80">{t('shipments.admin.noCouriers')}</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {couriers.map((courier) => (
              <li key={courier.id} className="rounded-box border border-base-300 bg-base-100 p-3">
                <p className="font-medium">{courier.full_name}</p>
                <p className="text-sm text-base-content/80">
                  {courier.capacity
                    ? t('shipments.admin.load', {
                        load: load(courier, all),
                        capacity: courier.capacity,
                      })
                    : t('shipments.admin.loadNoLimit', { count: load(courier, all) })}
                </p>
                <LoadedCount shipments={all.filter((s) => s.courier_id === courier.id)} />
                <Collected shipments={all.filter((s) => s.courier_id === courier.id)} />
                <CourierShifts
                  shifts={(shifts.data ?? []).filter((s) => s.courier_id === courier.id)}
                />
                <CourierCosts courier={courier} />
                <OptimizeRoute
                  courier={courier}
                  waiting={all.filter(
                    (s) => s.courier_id === courier.id && s.status === 'assigned',
                  )}
                  change={change}
                />
              </li>
            ))}
          </ul>
        )}
      </section>
      <Zones couriers={couriers} />
      <section className="flex flex-col gap-3" aria-labelledby="admin-shipments">
        <h2 id="admin-shipments" className="text-xl font-semibold">
          {t('shipments.admin.title')}
        </h2>
        <div role="tablist" className="flex flex-wrap gap-2">
          {(Object.keys(TABS) as Tab[]).map((key) => {
            const count = all.filter((s) =>
              (TABS[key] as readonly ShipmentStatus[]).includes(s.status),
            ).length
            return (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                className={`btn btn-sm ${tab === key ? 'btn-primary' : 'btn-outline'}`}
                onClick={() => {
                  setTab(key)
                }}
              >
                {t(`shipments.admin.tabs.${key}`)} ({count})
              </button>
            )
          })}
        </div>
        <ErrorAlert error={change.error ?? shipments.error} />
        <div role="tabpanel" className="flex flex-col gap-3">
          {shown.length === 0 ? (
            <p className="text-base-content/80">{t('shipments.admin.empty')}</p>
          ) : null}
          {shown.map((shipment) => (
            <ShipmentCard
              key={shipment.id}
              shipment={shipment}
              actions={
                <AdminActions shipment={shipment} couriers={couriers} all={all} change={change} />
              }
            />
          ))}
        </div>
      </section>
      <Privacy />
    </div>
  )
}

function AdminActions({
  shipment,
  couriers,
  all,
  change,
}: {
  shipment: ShipmentRead
  couriers: UserRead[]
  all: ShipmentRead[]
  change: Change
}) {
  const { t } = useTranslation()
  const selectId = useId()
  const [courierId, setCourierId] = useState('')
  const busy = change.isPending
  const id = shipment.id
  // A pickup goes on a route straight from the order: the package is still at the address.
  const status =
    shipment.status === 'created' && shipment.kind === 'pickup' ? 'in_warehouse' : shipment.status
  switch (status) {
    case 'created':
      return (
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={busy}
          onClick={() => {
            change.mutate(() => receiveShipment(id))
          }}
        >
          {t('shipments.admin.receive')}
        </button>
      )
    case 'in_warehouse':
      return (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (courierId) {
              change.mutate(() => assignShipment(id, { courier_id: Number(courierId) }))
            }
          }}
        >
          <div className="flex flex-col gap-1">
            <label htmlFor={selectId} className="text-sm font-medium">
              {t('shipments.admin.courier')}
            </label>
            <select
              id={selectId}
              className="select select-sm"
              value={courierId}
              onChange={(event) => {
                setCourierId(event.target.value)
              }}
            >
              <option value="">{t('shipments.admin.pickCourier')}</option>
              {couriers.map((courier) => {
                const full =
                  courier.capacity !== null &&
                  load(courier, all) + shipment.packages > courier.capacity
                return (
                  <option key={courier.id} value={courier.id} disabled={full}>
                    {full
                      ? t('shipments.admin.courierFull', { name: courier.full_name })
                      : courier.full_name}
                  </option>
                )
              })}
            </select>
          </div>
          <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !courierId}>
            {t('shipments.admin.assign')}
          </button>
        </form>
      )
    case 'assigned':
    case 'failed':
      return (
        <button
          type="button"
          className="btn btn-outline btn-sm"
          disabled={busy}
          onClick={() => {
            change.mutate(() => returnShipment(id))
          }}
        >
          {t('shipments.admin.return')}
        </button>
      )
    default:
      return null
  }
}

/** What a courier collected on delivery, in cash and by transfer, to square up at the end of the day. */
function Collected({ shipments }: { shipments: ShipmentRead[] }) {
  const { t, i18n } = useTranslation()
  const totals = new Map<string, { cash: number; transfer: number }>()
  for (const shipment of shipments) {
    const last = shipment.history.at(-1)
    if (shipment.status !== 'delivered' || !shipment.cod_minor || !last?.payment_method) continue
    const total = totals.get(shipment.currency) ?? { cash: 0, transfer: 0 }
    total[last.payment_method] += shipment.cod_minor
    totals.set(shipment.currency, total)
  }
  if (totals.size === 0) return null
  return (
    <>
      {[...totals].map(([currency, total]) => (
        <p key={currency} className="text-sm">
          {t('shipments.admin.collected', {
            cash: money(total.cash, currency, i18n.language),
            transfer: money(total.transfer, currency, i18n.language),
          })}
        </p>
      ))}
    </>
  )
}

/** One kilometer figure, with a decimal under ten so short routes don't all read the same. */
function km(meters: number, language: string): string {
  return new Intl.NumberFormat(language, {
    style: 'unit',
    unit: 'kilometer',
    maximumFractionDigits: meters < 10_000 ? 1 : 0,
  }).format(meters / 1000)
}

/** Reorder the stops a courier hasn't started, so the route is short and keeps every window. */
function OptimizeRoute({
  courier,
  waiting,
  change,
}: {
  courier: UserRead
  waiting: ShipmentRead[]
  change: Change
}) {
  const { t, i18n } = useTranslation()
  const [result, setResult] = useState<RouteOptimizationRead | null>(null)
  const [busy, setBusy] = useState(false)
  if (waiting.length < 2 && !result) return null
  return (
    <div className="mt-2 flex flex-col gap-1">
      <button
        type="button"
        className="btn btn-outline btn-sm self-start"
        disabled={busy || waiting.length < 2}
        onClick={() => {
          setBusy(true)
          change
            .mutateAsync(() => optimizeRoute({ courier_id: courier.id }))
            .then((answer) => {
              setResult(answer as RouteOptimizationRead)
            })
            .catch(() => {
              // The error shows above the list, as for any other change.
            })
            .finally(() => {
              setBusy(false)
            })
        }}
      >
        {busy ? t('shipments.admin.optimizing') : t('shipments.admin.optimize')}
      </button>
      {result ? (
        <p className="text-sm" role="status">
          {t('shipments.admin.optimized', {
            before: km(result.meters_before, i18n.language),
            after: km(result.meters_after, i18n.language),
          })}
          {result.unlocated > 0
            ? ` ${t('shipments.admin.unlocated', { count: result.unlocated })}`
            : ''}
        </p>
      ) : null}
    </div>
  )
}

/** How many of the stops not started yet the courier already scanned into the vehicle. */
function LoadedCount({ shipments }: { shipments: ShipmentRead[] }) {
  const { t } = useTranslation()
  const toLoad = shipments.filter((s) => s.status === 'assigned')
  if (toLoad.length === 0) return null
  const loaded = toLoad.filter((s) => s.loaded_at).length
  return (
    <p className="text-sm text-base-content/80">
      {t('shipments.courier.loaded', { loaded, total: toLoad.length })}
    </p>
  )
}

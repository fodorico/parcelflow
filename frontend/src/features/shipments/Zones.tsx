import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import {
  assignByZone,
  createZone,
  deleteZone,
  getListZonesQueryKey,
  useListZones,
} from '../../api/generated/api'
import type { UserRead, ZoneAssignmentRead } from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { useShipmentChange } from './useShipments'

/** The admin's zones: districts under a courier, and assigning the day's shipments by them. */
export function Zones({ couriers }: { couriers: UserRead[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const zones = useListZones()
  const change = useShipmentChange()
  const [result, setResult] = useState<ZoneAssignmentRead | null>(null)
  const nameId = useId()
  const districtsId = useId()
  const courierId = useId()
  const [name, setName] = useState('')
  const [districts, setDistricts] = useState('')
  const [courier, setCourier] = useState('')
  const busy = change.isPending
  const list = zones.data ?? []

  function reloadZones() {
    return queryClient.invalidateQueries({ queryKey: getListZonesQueryKey() })
  }

  function add() {
    const parts = districts
      .split(',')
      .map((d) => d.trim())
      .filter((d) => d !== '')
    change.mutate(
      () =>
        createZone({
          name: name.trim(),
          districts: parts,
          courier_id: courier ? Number(courier) : null,
        }),
      {
        onSuccess: () => {
          setName('')
          setDistricts('')
          setCourier('')
          void reloadZones()
        },
      },
    )
  }

  return (
    <section className="flex flex-col gap-3" aria-labelledby="admin-zones">
      <h2 id="admin-zones" className="text-xl font-semibold">
        {t('shipments.admin.zones.title')}
      </h2>
      <p className="text-sm text-base-content/80">{t('shipments.admin.zones.hint')}</p>
      {list.length === 0 ? (
        <p className="text-base-content/80">{t('shipments.admin.zones.empty')}</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {list.map((zone) => (
            <li
              key={zone.id}
              className="flex items-start gap-2 rounded-box border border-base-300 bg-base-100 p-3"
            >
              <div className="flex-1">
                <p className="font-medium">{zone.name}</p>
                <p className="text-sm">{zone.districts.join(', ')}</p>
                <p className="text-sm text-base-content/80">
                  {zone.courier_name ?? t('shipments.admin.zones.noCourier')}
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={busy}
                aria-label={t('shipments.admin.zones.remove', { name: zone.name })}
                onClick={() => {
                  change.mutate(() => deleteZone(zone.id), {
                    onSuccess: () => {
                      void reloadZones()
                    },
                  })
                }}
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="grid gap-2 sm:grid-cols-[1fr_2fr_1fr_auto] sm:items-end"
        onSubmit={(event) => {
          event.preventDefault()
          add()
        }}
      >
        <label className="flex flex-col gap-1" htmlFor={nameId}>
          <span className="text-sm">{t('shipments.admin.zones.name')}</span>
          <input
            id={nameId}
            className="input input-bordered"
            required
            maxLength={80}
            value={name}
            onChange={(e) => {
              setName(e.target.value)
            }}
          />
        </label>
        <label className="flex flex-col gap-1" htmlFor={districtsId}>
          <span className="text-sm">{t('shipments.admin.zones.districts')}</span>
          <input
            id={districtsId}
            className="input input-bordered"
            required
            value={districts}
            onChange={(e) => {
              setDistricts(e.target.value)
            }}
          />
        </label>
        <label className="flex flex-col gap-1" htmlFor={courierId}>
          <span className="text-sm">{t('shipments.admin.zones.courier')}</span>
          <select
            id={courierId}
            className="select select-bordered"
            value={courier}
            onChange={(e) => {
              setCourier(e.target.value)
            }}
          >
            <option value="">{t('shipments.admin.zones.noCourier')}</option>
            {couriers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn btn-outline" disabled={busy}>
          {t('shipments.admin.zones.add')}
        </button>
      </form>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || list.length === 0}
          onClick={() => {
            setResult(null)
            change.mutate(() => assignByZone(), {
              onSuccess: (data) => {
                setResult(data as ZoneAssignmentRead)
              },
            })
          }}
        >
          {busy ? t('shipments.admin.zones.assigning') : t('shipments.admin.zones.assign')}
        </button>
        {result ? (
          <p role="status" className="text-sm">
            {t('shipments.admin.zones.assigned', { count: result.assigned.length })}
            {result.unmatched > 0
              ? ` ${t('shipments.admin.zones.unmatched', { count: result.unmatched })}`
              : ''}
            {result.full > 0 ? ` ${t('shipments.admin.zones.full', { count: result.full })}` : ''}
          </p>
        ) : null}
      </div>
      <ErrorAlert error={change.error ?? zones.error} />
    </section>
  )
}

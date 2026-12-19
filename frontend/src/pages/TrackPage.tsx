import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import { useTrack } from '../api/generated/api'
import { ErrorAlert } from '../features/shipments/ErrorAlert'
import { StatusBadge } from '../features/shipments/StatusBadge'
import { formatTime, hour } from '../features/shipments/format'

/** Follows a shipment by its tracking code, with no account: where it stands and its steps. */
export function TrackPage() {
  const { t, i18n } = useTranslation()
  const { code } = useParams()
  const navigate = useNavigate()
  const inputId = useId()
  const [typed, setTyped] = useState(code ?? '')
  const tracking = useTrack(code ?? '', {
    query: { enabled: Boolean(code), retry: false, refetchInterval: 30_000 },
  })
  const shipment = tracking.data
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-12">
      <h1 className="text-2xl font-bold">{t('track.title')}</h1>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          const clean = typed.trim().toUpperCase()
          if (clean) void navigate(`/track/${encodeURIComponent(clean)}`)
        }}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor={inputId} className="text-sm font-medium">
            {t('track.code')}
          </label>
          <input
            id={inputId}
            className="input"
            placeholder="PF-ABCD2345"
            autoComplete="off"
            value={typed}
            onChange={(event) => {
              setTyped(event.target.value)
            }}
          />
        </div>
        <button type="submit" className="btn btn-primary">
          {t('track.submit')}
        </button>
      </form>
      <ErrorAlert error={tracking.error} />
      {shipment ? (
        <article className="card border border-base-300 bg-base-100">
          <div className="card-body gap-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="card-title">{shipment.tracking_code}</h2>
                <p className="text-sm text-base-content/80">
                  {shipment.district}, {shipment.city} ·{' '}
                  {t('shipments.packages', { count: shipment.packages })}
                </p>
                <p className="text-sm text-base-content/80">
                  {t('shipments.window', {
                    start: hour(shipment.window_start),
                    end: hour(shipment.window_end),
                  })}
                </p>
              </div>
              <StatusBadge status={shipment.status} />
            </div>
            {shipment.stops_before != null ? (
              <p className="font-medium">
                {shipment.stops_before === 0
                  ? t('track.next')
                  : t('track.before', { count: shipment.stops_before })}
              </p>
            ) : null}
            <ol className="flex flex-col gap-3" aria-label={t('shipments.history')}>
              {shipment.history.map((step) => (
                <li key={`${step.status}-${step.at}`} className="border-l-2 border-base-300 pl-3">
                  <p className="font-medium">{t(`shipments.status.${step.status}`)}</p>
                  <p className="text-sm text-base-content/80">
                    {formatTime(step.at, i18n.language)}
                    {step.reason ? ` · ${t(`shipments.reasons.${step.reason}`)}` : ''}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </article>
      ) : null}
    </div>
  )
}

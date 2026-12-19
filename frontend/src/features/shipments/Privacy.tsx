import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import {
  eraseNow,
  getReadPrivacyQueryKey,
  updatePrivacy,
  useReadPrivacy,
} from '../../api/generated/api'
import { ErrorAlert } from './ErrorAlert'
import { useShipmentChange } from './useShipments'

/** How many days the country keeps recipients' details after delivery, and erasing them now. */
export function Privacy() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const privacy = useReadPrivacy()
  const change = useShipmentChange()
  const daysId = useId()
  // What the admin typed; until then, what the server has.
  const [typed, setTyped] = useState<string | null>(null)
  const [erased, setErased] = useState<number | null>(null)
  const current = privacy.data?.retention_days
  const days = typed ?? (current != null ? String(current) : '')

  function reload() {
    void queryClient.invalidateQueries({ queryKey: getReadPrivacyQueryKey() })
  }

  return (
    <section className="flex flex-col gap-3" aria-labelledby="admin-privacy">
      <h2 id="admin-privacy" className="text-xl font-semibold">
        {t('privacy.title')}
      </h2>
      <p className="text-sm text-base-content/80">{t('privacy.hint')}</p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          const value = /^\d{1,4}$/.test(days.trim()) ? Number(days.trim()) : null
          change.mutate(() => updatePrivacy({ retention_days: value }), { onSuccess: reload })
        }}
      >
        <label className="flex flex-col gap-1" htmlFor={daysId}>
          <span className="text-sm">{t('privacy.days')}</span>
          <input
            id={daysId}
            className="input input-bordered w-32"
            inputMode="numeric"
            value={days}
            onChange={(e) => {
              setTyped(e.target.value)
            }}
          />
        </label>
        <button type="submit" className="btn btn-outline" disabled={change.isPending}>
          {t('privacy.save')}
        </button>
        <button
          type="button"
          className="btn btn-error btn-outline"
          disabled={change.isPending || current == null || privacy.data?.erasable_now === 0}
          onClick={() => {
            change.mutate(() => eraseNow(), {
              onSuccess: (data) => {
                setErased((data as { erased: number }).erased)
                reload()
              },
            })
          }}
        >
          {t('privacy.eraseNow', { count: privacy.data?.erasable_now ?? 0 })}
        </button>
      </form>
      {erased != null ? (
        <p role="status" className="text-sm">
          {t('privacy.erased', { count: erased })}
        </p>
      ) : null}
      <ErrorAlert error={change.error ?? privacy.error} />
    </section>
  )
}

import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import {
  createWebhook,
  deleteWebhook,
  getListWebhooksQueryKey,
  testWebhook,
  useListWebhooks,
} from '../../api/generated/api'
import type { WebhookTestRead } from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { useShipmentChange } from './useShipments'

/** The customer's online store hears when their shipments change: opened only when asked for. */
export function WebhooksSection() {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <details
      className="rounded-box border border-base-300 bg-base-100 p-3"
      onToggle={(event) => {
        setOpen(event.currentTarget.open)
      }}
    >
      <summary className="cursor-pointer font-medium">{t('webhooks.title')}</summary>
      {open ? <Webhooks /> : null}
    </details>
  )
}

function Webhooks() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const hooks = useListWebhooks()
  const change = useShipmentChange()
  const urlId = useId()
  const [url, setUrl] = useState('')
  const [tried, setTried] = useState<Record<string, WebhookTestRead>>({})
  const reload = () => {
    void queryClient.invalidateQueries({ queryKey: getListWebhooksQueryKey() })
  }
  return (
    <div className="mt-3 flex flex-col gap-3">
      <p className="text-sm text-base-content/80">{t('webhooks.hint')}</p>
      <ul className="flex flex-col gap-2">
        {(hooks.data ?? []).map((hook) => (
          <li key={hook.id} className="flex flex-col gap-1 rounded-box border border-base-300 p-2">
            <p className="break-all font-medium">{hook.url}</p>
            <p className="text-sm">
              {t('webhooks.secret')} <code className="break-all">{hook.secret}</code>
            </p>
            <p className="text-sm text-base-content/80">
              {hook.last_status != null
                ? t('webhooks.lastStatus', { status: hook.last_status })
                : hook.last_error
                  ? t('webhooks.lastError')
                  : t('webhooks.never')}
            </p>
            <TestResult result={tried[hook.id]} />
            <div className="flex gap-2">
              <button
                type="button"
                className="btn btn-outline btn-sm"
                disabled={change.isPending}
                onClick={() => {
                  change.mutate(() => testWebhook(hook.id), {
                    onSuccess: (data) => {
                      setTried((all) => ({ ...all, [hook.id]: data as WebhookTestRead }))
                      reload()
                    },
                  })
                }}
              >
                {t('webhooks.test')}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={change.isPending}
                onClick={() => {
                  change.mutate(() => deleteWebhook(hook.id), { onSuccess: reload })
                }}
              >
                {t('webhooks.remove')}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          change.mutate(() => createWebhook({ url: url.trim() }), {
            onSuccess: () => {
              setUrl('')
              reload()
            },
          })
        }}
      >
        <label className="flex grow flex-col gap-1" htmlFor={urlId}>
          <span className="text-sm">{t('webhooks.url')}</span>
          <input
            id={urlId}
            type="url"
            required
            className="input input-bordered"
            placeholder="https://"
            value={url}
            onChange={(e) => {
              setUrl(e.target.value)
            }}
          />
        </label>
        <button type="submit" className="btn btn-outline" disabled={change.isPending}>
          {t('webhooks.add')}
        </button>
      </form>
      <ErrorAlert error={change.error ?? hooks.error} />
    </div>
  )
}

function TestResult({ result }: { result: WebhookTestRead | undefined }) {
  const { t } = useTranslation()
  if (!result) return null
  return (
    <p role="status" className="text-sm">
      {result.status != null
        ? t('webhooks.tested', { status: result.status })
        : t('webhooks.unreachable')}
    </p>
  )
}

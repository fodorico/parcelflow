import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { createShipment } from '../../api/generated/api'
import { CustomerExtras } from './CustomerExtras'
import { ErrorAlert } from './ErrorAlert'
import { NewShipmentForm } from './NewShipmentForm'
import { ShipmentCard } from './ShipmentCard'
import { WebhooksSection } from './Webhooks'
import { ImportShipments } from './ImportShipments'
import { useShipmentChange, useShipments } from './useShipments'

/** A customer's shipments, newest first, and the form for a new one. */
export function CustomerWorkspace() {
  const { t } = useTranslation()
  const shipments = useShipments()
  const change = useShipmentChange()
  const [creating, setCreating] = useState(false)
  return (
    <section className="flex flex-col gap-3" aria-labelledby="customer-shipments">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="customer-shipments" className="text-xl font-semibold">
          {t('shipments.customer.title')}
        </h2>
        {creating ? null : (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setCreating(true)
            }}
          >
            {t('shipments.new.open')}
          </button>
        )}
      </div>
      <ErrorAlert error={change.error ?? shipments.error} />
      {creating ? (
        <NewShipmentForm
          pending={change.isPending}
          onCancel={() => {
            setCreating(false)
          }}
          onSubmit={(data) => {
            change.mutate(() => createShipment(data), {
              onSuccess: () => {
                setCreating(false)
              },
            })
          }}
        />
      ) : null}
      {shipments.data?.length === 0 ? (
        <p className="text-base-content/80">{t('shipments.customer.empty')}</p>
      ) : null}
      {shipments.data?.map((shipment) => (
        <ShipmentCard
          key={shipment.id}
          shipment={shipment}
          actions={
            <CustomerExtras
              shipment={shipment}
              change={change}
              returning={shipments.data.some((s) => s.return_of_id === shipment.id)}
            />
          }
        />
      ))}
      <ImportShipments />
      <WebhooksSection />
    </section>
  )
}

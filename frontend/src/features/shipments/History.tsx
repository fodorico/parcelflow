import { useTranslation } from 'react-i18next'
import { getGetProofUrl } from '../../api/generated/api'
import type { ShipmentRead } from '../../api/generated/model'
import { formatTime } from './format'

/** Every change of the shipment, oldest first, with who did it and the proof of delivery. */
export function History({ shipment }: { shipment: ShipmentRead }) {
  const { t, i18n } = useTranslation()
  return (
    <ol className="flex flex-col gap-3" aria-label={t('shipments.history')}>
      {shipment.history.map((event) => (
        <li key={event.id} className="border-l-2 border-base-300 pl-3">
          <p className="font-medium">{t(`shipments.status.${event.status}`)}</p>
          <p className="text-sm text-base-content/80">
            {formatTime(event.at, i18n.language)} · {t(`roles.${event.by_role}`)}
          </p>
          {event.reason ? (
            <p className="text-sm">{t(`shipments.reasons.${event.reason}`)}</p>
          ) : null}
          {event.received_by ? (
            <p className="text-sm">{t('shipments.receivedBy', { name: event.received_by })}</p>
          ) : null}
          {event.has_photo || event.has_signature ? (
            <div className="mt-2 flex flex-wrap gap-2">
              {event.has_photo ? (
                <img
                  src={getGetProofUrl(shipment.id, event.id, 'photo')}
                  alt={t('shipments.proofPhoto')}
                  className="h-32 rounded-box border border-base-300 object-cover"
                  loading="lazy"
                />
              ) : null}
              {event.has_signature ? (
                <img
                  src={getGetProofUrl(shipment.id, event.id, 'signature')}
                  alt={t('shipments.proofSignature')}
                  className="h-32 rounded-box border border-base-300 bg-white object-contain"
                  loading="lazy"
                />
              ) : null}
            </div>
          ) : null}
        </li>
      ))}
    </ol>
  )
}

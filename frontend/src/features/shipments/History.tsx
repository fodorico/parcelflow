import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getGetProofUrl } from '../../api/generated/api'
import type { ShipmentRead } from '../../api/generated/model'
import { formatTime } from './format'

/** Every change of the shipment, oldest first, with who did it, the proof of delivery and the
 * photo of a failed visit. */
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
                <ProofImage
                  src={getGetProofUrl(shipment.id, event.id, 'photo')}
                  alt={t(
                    event.status === 'failed' ? 'shipments.visitPhoto' : 'shipments.proofPhoto',
                  )}
                  className="object-cover"
                />
              ) : null}
              {event.has_signature ? (
                <ProofImage
                  src={getGetProofUrl(shipment.id, event.id, 'signature')}
                  alt={t('shipments.proofSignature')}
                  className="bg-white object-contain"
                />
              ) : null}
            </div>
          ) : null}
        </li>
      ))}
    </ol>
  )
}

/** A proof photo or signature; one that can't be loaded says so instead of a broken image. */
function ProofImage({ src, alt, className }: { src: string; alt: string; className: string }) {
  const { t } = useTranslation()
  const [failed, setFailed] = useState(false)
  if (failed) {
    return (
      <p className="flex h-32 w-40 items-center rounded-box border border-base-300 p-3 text-sm">
        {alt}: {t('shipments.proofMissing')}
      </p>
    )
  }
  return (
    <img
      src={src}
      alt={alt}
      className={`h-32 rounded-box border border-base-300 ${className}`}
      loading="lazy"
      onError={() => {
        setFailed(true)
      }}
    />
  )
}

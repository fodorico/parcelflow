import { useTranslation } from 'react-i18next'
import type { ShipmentStatus } from '../../api/generated/model'
import { STATUS_BADGE } from './format'

export function StatusBadge({ status }: { status: ShipmentStatus }) {
  const { t } = useTranslation()
  return (
    <span className={`badge badge-soft ${STATUS_BADGE[status]} whitespace-nowrap`}>
      {t(`shipments.status.${status}`)}
    </span>
  )
}

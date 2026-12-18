import { useTranslation } from 'react-i18next'
import { useCurrentUser } from '../features/auth/session'
import { AdminWorkspace } from '../features/shipments/AdminWorkspace'
import { CourierWorkspace } from '../features/shipments/CourierWorkspace'
import { CustomerWorkspace } from '../features/shipments/CustomerWorkspace'
import { countryName } from '../i18n/countries'

/** Each role's panel: who is signed in, then their shipments. */
export function DashboardPage() {
  const { t, i18n } = useTranslation()
  const user = useCurrentUser()
  if (!user) return null
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 py-8">
      <div>
        <h1 className="text-3xl font-bold">{t('dashboard.welcome', { name: user.full_name })}</h1>
        <p className="text-lg">
          {t('dashboard.signedInAs', {
            role: t(`roles.${user.role}`),
            country: countryName(user.country_code, i18n.language),
          })}
        </p>
      </div>
      {user.role === 'customer' ? <CustomerWorkspace /> : null}
      {user.role === 'courier' ? <CourierWorkspace /> : null}
      {user.role === 'admin' ? <AdminWorkspace admin={user} /> : null}
    </div>
  )
}

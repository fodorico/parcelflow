import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

/** What a screen shows instead of the router's developer page when it breaks while rendering. */
export function RouteErrorPage() {
  const { t } = useTranslation()
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 py-12 text-center">
      <h1 className="text-2xl font-semibold">{t('routeError.title')}</h1>
      <p>{t('routeError.body')}</p>
      <div className="flex flex-wrap justify-center gap-2">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            window.location.reload()
          }}
        >
          {t('routeError.reload')}
        </button>
        <Link to="/" reloadDocument className="btn btn-outline">
          {t('routeError.home')}
        </Link>
      </div>
    </main>
  )
}

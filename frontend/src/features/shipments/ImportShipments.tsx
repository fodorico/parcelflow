import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { importShipments } from '../../api/generated/api'
import type { ShipmentCreate } from '../../api/generated/model'
import { ErrorAlert } from './ErrorAlert'
import { shipmentsFromCsv, type ImportProblem } from './csv'
import { useShipmentChange } from './useShipments'

/** A store sends the shipments of a spreadsheet (CSV) at once: all of them or none. */
export function ImportShipments() {
  const { t } = useTranslation()
  const change = useShipmentChange()
  const fileId = useId()
  const [ready, setReady] = useState<ShipmentCreate[] | null>(null)
  const [problem, setProblem] = useState<ImportProblem | null>(null)
  const [done, setDone] = useState<number | null>(null)
  return (
    <details className="rounded-box border border-base-300 bg-base-100 p-3">
      <summary className="cursor-pointer font-medium">{t('import.title')}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <p className="text-sm text-base-content/80">{t('import.hint')}</p>
        <label className="flex flex-col gap-1" htmlFor={fileId}>
          <span className="text-sm">{t('import.file')}</span>
          <input
            id={fileId}
            type="file"
            accept=".csv,text/csv"
            className="file-input file-input-bordered"
            onChange={(event) => {
              setDone(null)
              setReady(null)
              setProblem(null)
              const file = event.target.files?.[0]
              if (!file) return
              void file.text().then((text) => {
                const result = shipmentsFromCsv(text)
                if ('problem' in result) setProblem(result.problem)
                else setReady(result.shipments)
              })
            }}
          />
        </label>
        {problem ? (
          <p role="alert" className="text-sm text-error">
            {t('import.problem', {
              row: problem.row,
              column: t(`import.columns.${problem.column}`),
            })}
          </p>
        ) : null}
        {ready ? (
          <button
            type="button"
            className="btn btn-primary self-start"
            disabled={change.isPending || ready.length === 0 || ready.length > 500}
            onClick={() => {
              change.mutate(() => importShipments({ shipments: ready }), {
                onSuccess: () => {
                  setDone(ready.length)
                  setReady(null)
                },
              })
            }}
          >
            {ready.length > 500 ? t('import.tooMany') : t('import.send', { count: ready.length })}
          </button>
        ) : null}
        {done != null ? (
          <p role="status" className="text-sm">
            {t('import.done', { count: done })}
          </p>
        ) : null}
        <ErrorAlert error={change.error} />
      </div>
    </details>
  )
}

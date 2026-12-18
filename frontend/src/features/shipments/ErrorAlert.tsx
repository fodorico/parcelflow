import { errorMessage } from '../../api/errors'

export function ErrorAlert({ error }: { error: unknown }) {
  if (!error) return null
  return (
    <div role="alert" className="alert alert-error alert-soft">
      {errorMessage(error)}
    </div>
  )
}

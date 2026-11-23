import { ApiError } from '../api/ApiError'

export function WorkError({ error, fallback, retry }: {
  error: unknown
  fallback: string
  retry?: () => void
}) {
  const details = error instanceof ApiError ? error.details : undefined
  const errors = details && typeof details === 'object' && 'errors' in details &&
    Array.isArray(details.errors) ? details.errors : []

  return (
    <div role="alert" className="work-error">
      <p>{error instanceof ApiError ? error.message : fallback}</p>
      {errors.map((item: unknown, index) => {
        if (!item || typeof item !== 'object' || !('message' in item) ||
            typeof item.message !== 'string') return null
        return (
          <p key={index}>
            {'field' in item && typeof item.field === 'string' && item.field !== 'body'
              ? `${item.field.replace(/^body\./, '').replaceAll('_', ' ')}: `
              : ''}
            {item.message}
          </p>
        )
      })}
      {retry && <button type="button" onClick={retry}>Try again</button>}
    </div>
  )
}

// All calls go to the FastAPI backend (see vite.config.js proxy).
export const api = async (path, body, options = {}) => {
  const method = options.method || (body === undefined ? 'GET' : 'POST')
  const headers = { ...options.headers }
  const request = { method, headers }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    request.body = JSON.stringify(body)
  }

  const response = await fetch('/api' + path, request)
  if (!response.ok) {
    let message = `API error ${response.status}`
    try {
      const error = await response.json()
      if (typeof error.detail === 'string') message = error.detail
      else if (Array.isArray(error.detail)) {
        message = error.detail.map((item) => {
          if (typeof item === 'string') return item
          if (!item || typeof item !== 'object') return String(item)
          const location = Array.isArray(item.loc) ? `${item.loc.join('.')}: ` : ''
          return location + (item.msg || JSON.stringify(item))
        }).join('; ') || message
      } else if (error.detail) message = JSON.stringify(error.detail)
    } catch {
      // Keep the HTTP status message when the server does not return JSON.
    }
    throw new Error(message)
  }
  if (response.status === 204) return null
  if (options.responseType === 'blob') return response.blob()
  return response.json()
}

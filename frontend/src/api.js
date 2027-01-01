/*
 * The only file that makes requests. All of them go to the Python API under /api; the interface
 * knows neither the address of Frappe nor a key for it.
 */

export class ApiError extends Error {
  /**
   * `message` and `fields` ({ name: text }) are written for the user.
   * `mayBeSaved` is true if a change was sent but its outcome is not known.
   */
  constructor({ status = 0, code, message, fields = {}, mayBeSaved = false }) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
    this.mayBeSaved = mayBeSaved
  }
}

export function getOptions(signal) {
  return request('GET', '/options', { signal })
}

export function listTickets({ status, category }, signal) {
  return request('GET', `/tickets${query({ status, category })}`, { signal })
}

export function getTicket(id, signal) {
  return request('GET', ticketPath(id), { signal })
}

export function getHistory(id, signal) {
  return request('GET', `${ticketPath(id)}/history`, { signal })
}

export function createTicket(ticket) {
  return request('POST', '/tickets', { body: ticket })
}

export function changeStatus(id, status, resolutionNote) {
  // JSON leaves out undefined values. The API accepts a note only for the status Resolved.
  const body = { status, resolution_note: resolutionNote }
  return request('PATCH', `${ticketPath(id)}/status`, { body })
}

function ticketPath(id) {
  return `/tickets/${encodeURIComponent(id)}`
}

function query(values) {
  const set = Object.entries(values).filter(([, value]) => value)
  return set.length ? `?${new URLSearchParams(set)}` : ''
}

async function request(method, path, { body, signal } = {}) {
  let response
  let answer
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      cache: 'no-store', // Tickets also change in Frappe, so an old answer is of no use.
      headers: body && { 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
    })
    answer = await response.json()
  } catch (error) {
    if (signal?.aborted) throw error
    throw noAnswer(method, response?.status)
  }

  if (response.ok) return answer
  if (!answer?.error) throw noAnswer(method, response.status)
  const { code, message, fields } = answer.error
  const mayBeSaved = code === 'outcome_unknown'
  throw new ApiError({ status: response.status, code, message, fields, mayBeSaved })
}

/** The network failed, or something other than the Python API answered. */
function noAnswer(method, status) {
  const mayBeSaved = method !== 'GET'
  const message = mayBeSaved
    ? 'No answer came back. Make sure that the Python API is running, then check before you try again.'
    : 'The server did not answer. Check that the Python API is running, then try again.'
  return new ApiError({ status, code: 'no_answer', message, mayBeSaved })
}

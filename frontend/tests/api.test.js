import { expect, test, vi } from 'vitest'

import { changeStatus, createTicket, getTicket, listTickets } from '../src/api.js'
import { fakeApi, json, problem, ticket } from './fakeApi.jsx'

async function errorOf(promise) {
  return promise.then(
    () => expect.unreachable('The request should have failed'),
    (error) => error,
  )
}

test('sends only the filters that are set', async () => {
  const requests = fakeApi({ 'GET /api/tickets': [] })

  await listTickets({ status: 'In Progress', category: '' })

  expect(requests[0].query).toEqual({ status: 'In Progress' })
})

test('returns the ticket that the API created', async () => {
  const requests = fakeApi({ 'POST /api/tickets': json(ticket(), 201) })

  const created = await createTicket({ title: 'VPN client closes on start' })

  expect(created.id).toBe('0021')
  expect(requests[0].body).toEqual({ title: 'VPN client closes on start' })
})

test('sends a resolution note only when there is one', async () => {
  // The API refuses a note for any status but Resolved.
  const requests = fakeApi({ 'PATCH /api/tickets/0021/status': ticket() })

  await changeStatus('0021', 'In Progress')
  await changeStatus('0021', 'Resolved', 'Reinstalled the client.')

  expect(requests[0].body).toEqual({ status: 'In Progress' })
  expect(requests[1].body).toEqual({
    status: 'Resolved',
    resolution_note: 'Reinstalled the client.',
  })
})

test('cannot be led to another address by a ticket number', async () => {
  const requests = fakeApi({ 'GET /api/tickets/..%2Foptions': ticket() })

  await getTicket('../options')

  expect(requests[0].call).toBe('GET /api/tickets/..%2Foptions')
})

test('passes on the message and the fields of an error', async () => {
  fakeApi({
    'POST /api/tickets': problem(422, 'validation_error', 'Please correct the fields.', {
      title: 'This field is required.',
    }),
  })

  const error = await errorOf(createTicket({}))

  expect(error.status).toBe(422)
  expect(error.code).toBe('validation_error')
  expect(error.message).toBe('Please correct the fields.')
  expect(error.fields).toEqual({ title: 'This field is required.' })
})

test('explains an answer that does not come from the Python API', async () => {
  // This is what the development server sends while the Python API is stopped.
  fakeApi({ 'GET /api/tickets/0021': new Response('', { status: 502 }) })

  const error = await errorOf(getTicket('0021'))

  expect(error.code).toBe('no_answer')
  expect(error.message).toContain('Python API')
  expect(error.fields).toEqual({})
})

test('explains that the network failed', async () => {
  vi.stubGlobal('fetch', () => Promise.reject(new TypeError('Failed to fetch')))

  const error = await errorOf(getTicket('0021'))

  expect(error.code).toBe('no_answer')
  expect(error.message).not.toContain('Failed to fetch')
})

test('does not turn a cancelled request into an error message', async () => {
  fakeApi({ 'GET /api/tickets/0021': ticket() })

  const error = await errorOf(getTicket('0021', AbortSignal.abort()))

  expect(error.name).toBe('AbortError')
})

test.each([
  ['a lost answer when saving', () => new Response('', { status: 502 }), true],
  ['an unreadable answer when saving', () => new Response('<html>', { status: 200 }), true],
  ['a timeout when saving', () => problem(504, 'outcome_unknown', 'Check first.'), true],
  ['a refusal by the API', () => problem(503, 'frappe_unavailable', 'Not saved.'), false],
])('knows whether something may have been saved: %s', async (_name, answer, mayBeSaved) => {
  fakeApi({ 'POST /api/tickets': answer })

  const error = await errorOf(createTicket({}))

  expect(error.mayBeSaved).toBe(mayBeSaved)
  // Reloading would throw away what is in the form.
  expect(error.message).not.toMatch(/reload/i)
})

test('never says that reading may have saved something', async () => {
  fakeApi({ 'GET /api/tickets/0021': new Response('', { status: 502 }) })

  expect((await errorOf(getTicket('0021'))).mayBeSaved).toBe(false)
})

import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'

import { calls, fakeApi, json, open, problem, ticket } from './fakeApi.jsx'

const CREATE = 'POST /api/tickets'
const VALUES = {
  Title: 'VPN client closes on start',
  Description: 'It opens and closes.',
  Category: 'Performance',
  'Requester email': 'asha@campus.example',
}

async function openForm(values = VALUES) {
  open('/tickets/new')
  await screen.findByRole('option', { name: 'Performance' })
  for (const [label, value] of Object.entries(values)) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } })
  }
}

function submit() {
  fireEvent.click(screen.getByRole('button', { name: /^Creat(e|ing) ticket/ }))
}

function describedBy(control) {
  const ids = (control.getAttribute('aria-describedby') ?? '').split(' ').filter(Boolean)
  return ids.map((id) => document.getElementById(id).textContent).join(' ')
}

test('creates a ticket, opens it and says so', async () => {
  const requests = fakeApi({
    [CREATE]: json(ticket(), 201),
    'GET /api/tickets/0021': ticket(),
    'GET /api/tickets/0021/history': [],
  })
  await openForm()
  submit()

  await screen.findByRole('heading', { level: 1, name: /VPN client closes on start/ })
  expect(calls(requests, CREATE)[0].body).toEqual({
    title: 'VPN client closes on start',
    description: 'It opens and closes.',
    category: 'Performance',
    requester_email: 'asha@campus.example',
  })
  expect(screen.getByRole('status').textContent).toContain('Ticket 0021 was created')
})

test('points out every missing field without asking the API', async () => {
  const requests = fakeApi()
  await openForm({ Title: '   ' })
  submit()

  for (const label of Object.keys(VALUES)) {
    const control = screen.getByLabelText(label)
    expect(control.getAttribute('aria-invalid')).toBe('true')
    expect(describedBy(control)).toMatch(/^(Enter|Describe|Choose)/)
  }
  expect(document.activeElement).toBe(screen.getByLabelText('Title'))
  expect(calls(requests, CREATE)).toHaveLength(0)
})

test.each([
  ['Title', 'x'.repeat(141), '140'],
  ['Title', 'Page <script> fails', 'angle brackets'],
  ['Description', 'x'.repeat(5001), '5000'],
  ['Requester email', 'asha.campus.example', 'email address'],
])('checks the %s before sending', async (label, value, message) => {
  const requests = fakeApi()
  await openForm({ ...VALUES, [label]: value })
  submit()

  expect(describedBy(screen.getByLabelText(label))).toContain(message)
  expect(calls(requests, CREATE)).toHaveLength(0)
})

test('accepts values that are exactly as long as allowed', async () => {
  const requests = fakeApi({ [CREATE]: problem(503, 'frappe_unavailable', 'Not saved.') })
  await openForm({ ...VALUES, Title: 'é'.repeat(139) + '😀', Description: 'x'.repeat(5000) })
  submit()

  await waitFor(() => expect(calls(requests, CREATE)).toHaveLength(1))
})

test('is not stricter than Python about spaces inside a title', async () => {
  // Python counts several spaces as one.
  const requests = fakeApi({ [CREATE]: problem(503, 'frappe_unavailable', 'Not saved.') })
  await openForm({ ...VALUES, Title: `a${' '.repeat(200)}b` })
  submit()

  await waitFor(() => expect(calls(requests, CREATE)).toHaveLength(1))
})

test.each(['a@test', 'asha@campus'])('leaves the decision about %s to Python', async (address) => {
  // Python accepts the first, which has the reserved name for tests, and refuses the second.
  const requests = fakeApi({ [CREATE]: problem(503, 'frappe_unavailable', 'Not saved.') })
  await openForm({ ...VALUES, 'Requester email': address })
  submit()

  await waitFor(() => expect(calls(requests, CREATE)).toHaveLength(1))
})

test('takes back a message as soon as the field is changed', async () => {
  fakeApi()
  await openForm({ ...VALUES, Title: '' })
  submit()
  const title = screen.getByLabelText('Title')

  fireEvent.change(title, { target: { value: 'V' } })

  expect(title.getAttribute('aria-invalid')).toBeNull()
})

test('shows what the API refuses beside the field and keeps the input', async () => {
  // Python has the last word. This address passes the simple check in the browser.
  fakeApi({
    [CREATE]: problem(422, 'validation_error', 'Please correct the highlighted fields.', {
      requester_email: 'Enter a valid email address, such as asha@campus.example.',
    }),
  })
  await openForm({ ...VALUES, 'Requester email': 'asha@campus..example' })
  submit()

  const email = screen.getByLabelText('Requester email')
  await waitFor(() => expect(describedBy(email)).toContain('such as asha@campus.example'))
  expect(document.activeElement).toBe(email)
  expect(email.value).toBe('asha@campus..example')
  expect(screen.getByLabelText('Title').value).toBe(VALUES.Title)
})

test('does not lose a message about something that has no field', async () => {
  fakeApi({
    [CREATE]: problem(422, 'validation_error', 'Please correct the highlighted fields.', {
      priority: 'This field is not accepted.',
    }),
  })
  await openForm()
  submit()

  expect((await screen.findByRole('alert')).textContent).toContain('This field is not accepted.')
})

test('says that nothing was saved, keeps the input and can try again', async () => {
  const requests = fakeApi({
    [CREATE]: problem(503, 'frappe_unavailable', 'Frappe cannot be reached. Nothing was saved.'),
  })
  await openForm()
  submit()

  expect((await screen.findByRole('alert')).textContent).toContain('Nothing was saved.')
  expect(screen.getByLabelText('Description').value).toBe(VALUES.Description)
  submit()
  await waitFor(() => expect(calls(requests, CREATE)).toHaveLength(2))
})

test('asks to check the list first when the outcome is not known', async () => {
  fakeApi({
    [CREATE]: problem(504, 'outcome_unknown', 'Frappe did not answer in time.'),
    'GET /api/tickets': [],
  })
  await openForm()
  submit()

  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('It is not known whether this was saved')
  expect(screen.getByLabelText('Title').value).toBe(VALUES.Title)
  // In a new tab, so that the input is not lost.
  expect(screen.getByRole('link', { name: /ticket list/ }).getAttribute('target')).toBe('_blank')
})

test('sends a ticket only once when two clicks arrive before the page is drawn again', async () => {
  const requests = fakeApi({ [CREATE]: () => new Promise(() => {}) })
  await openForm()
  const button = screen.getByRole('button', { name: 'Create ticket' })
  await act(async () => {
    button.click()
    button.click()
  })

  expect(calls(requests, CREATE)).toHaveLength(1)
})

test('sends a ticket only once when the button is clicked twice', async () => {
  const requests = fakeApi({ [CREATE]: () => new Promise(() => {}) })
  await openForm()
  submit()
  submit()

  await screen.findByRole('button', { name: 'Creating ticket' })
  expect(calls(requests, CREATE)).toHaveLength(1)
})

test('explains that the categories are missing and loads them again', async () => {
  let isDown = true
  fakeApi({
    'GET /api/options': () =>
      isDown ? new Response('', { status: 502 }) : { statuses: [], categories: ['Performance'] },
  })
  open('/tickets/new')
  expect((await screen.findByRole('alert')).textContent).toContain('did not answer')

  isDown = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('option', { name: 'Performance' })).toBeTruthy()
})

test('does not pull the user back who left while the ticket was being created', async () => {
  let answer
  const requests = fakeApi({
    [CREATE]: () => new Promise((resolve) => (answer = resolve)),
    'GET /api/tickets': [],
  })
  await openForm()
  submit()
  await waitFor(() => expect(answer).toBeTruthy())
  fireEvent.click(screen.getByRole('link', { name: 'Cancel' }))
  await screen.findByRole('heading', { name: 'No tickets yet' })

  await act(async () => answer(json(ticket(), 201)))

  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Tickets')
  expect(calls(requests, 'GET /api/tickets/0021')).toHaveLength(0)
})

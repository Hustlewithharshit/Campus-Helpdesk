import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  calls,
  fakeApi,
  fakeInterval,
  nextRefresh,
  open,
  problem,
  returnToTab,
  ticket,
} from './fakeApi.jsx'

const TICKET = 'GET /api/tickets/0021'
const HISTORY = 'GET /api/tickets/0021/history'
const CHANGE = 'PATCH /api/tickets/0021/status'

const IN_PROGRESS = ticket({
  status: 'In Progress',
  allowed_statuses: ['Resolved'],
  updated_at: '2026-12-21T09:00:00+05:30',
})
const RESOLVED = ticket({
  status: 'Resolved',
  allowed_statuses: [],
  updated_at: '2026-12-22T12:00:00+05:30',
  resolution_note: 'Reinstalled the client.',
})
const STARTED = {
  from_status: 'Open',
  to_status: 'In Progress',
  changed_at: '2026-12-21T09:00:00+05:30',
  changed_by: 'Administrator',
  resolution_note: null,
}
const FINISHED = {
  from_status: 'In Progress',
  to_status: 'Resolved',
  changed_at: '2026-12-22T12:00:00+05:30',
  changed_by: 'Campus Helpdesk API',
  resolution_note: 'Reinstalled the client.',
}

/** The page that students use. */
function openTicket(shown, answers = {}, address = '/tickets/0021') {
  const requests = fakeApi({ [TICKET]: shown, [HISTORY]: [], ...answers })
  open(address)
  return requests
}

/** The same ticket at the separate address, where its status can be changed. */
function openForSupport(shown, answers) {
  return openTicket(shown, answers, '/support/tickets/0021')
}

function button(name) {
  return screen.findByRole('button', { name })
}

async function resolveWith(note) {
  fireEvent.change(await screen.findByLabelText('Resolution note'), { target: { value: note } })
  fireEvent.click(await button('Resolve ticket'))
}

test('shows the complete ticket', async () => {
  openTicket(RESOLVED)

  const heading = await screen.findByRole('heading', { level: 1 })
  expect(heading.textContent).toContain('VPN client closes on start')
  const main = within(screen.getByRole('main'))
  for (const text of [/0021/, 'Performance', 'asha@campus.example', 'Reinstalled the client.']) {
    expect(main.getAllByText(text).length).toBeGreaterThan(0)
  }
  expect(main.getByText('Resolved')).toBeTruthy()
  expect(main.getByText(/It opens and closes/).textContent).toBe('It opens and closes.\nSince Monday.')
  expect(main.getAllByText(/20 Dec 2026/).length).toBeGreaterThan(0)
})

test('shows text from a ticket as text, never as HTML', async () => {
  const text = '<img src=x onerror="alert(1)"> & <b>bold</b>'
  openTicket(ticket({ title: text, description: text }))

  expect(await screen.findByText(text, { selector: 'p' })).toBeTruthy()
  expect(document.querySelector('img, b')).toBeNull()
})

test.each([ticket(), IN_PROGRESS, RESOLVED])(
  'gives students no way to change a ticket that is $status',
  async (shown) => {
    openTicket(shown, { [HISTORY]: [STARTED] })
    await screen.findByText('Open to In Progress')

    const main = within(screen.getByRole('main'))
    expect(main.queryByRole('button')).toBeNull()
    expect(main.queryByRole('textbox')).toBeNull()
    expect(main.queryByText(/update status/i)).toBeNull()
  },
)

test('says on the support page that the address is not protected', async () => {
  openForSupport(ticket())

  expect(await screen.findByText(/no login protects it/)).toBeTruthy()
})

test('offers exactly the changes that the API allows', async () => {
  openForSupport(ticket())

  expect(await button('Move to In Progress')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Resolve ticket' })).toBeNull()
  expect(screen.queryByLabelText('Resolution note')).toBeNull()
})

test('offers no change when the API allows none', async () => {
  openForSupport(RESOLVED)

  expect(await screen.findByText(/status cannot be changed/)).toBeTruthy()
  expect(within(screen.getByRole('main')).queryByRole('button')).toBeNull()
})

test('explains a status that only Helpdesk has', async () => {
  openForSupport(ticket({ status: 'Closed', allowed_statuses: [] }))

  expect(await screen.findByText(/not part of this workflow/)).toBeTruthy()
  expect(screen.getByText('Closed')).toBeTruthy()
})

test('starts work on a ticket and shows the new history', async () => {
  let isStarted = false
  const requests = openForSupport(ticket(), {
    [HISTORY]: () => (isStarted ? [STARTED] : []),
    [CHANGE]: () => {
      isStarted = true
      return IN_PROGRESS
    },
  })
  fireEvent.click(await button('Move to In Progress'))

  expect(await screen.findByText('Open to In Progress')).toBeTruthy()
  expect(screen.getByRole('status').textContent).toContain('Ticket 0021 is now In Progress')
  expect(await screen.findByLabelText('Resolution note')).toBeTruthy()
  expect(calls(requests, CHANGE).map((r) => r.body)).toEqual([{ status: 'In Progress' }])
  // The answer to the change is the new ticket, so it is not loaded a second time.
  expect(calls(requests, TICKET)).toHaveLength(1)
  // The button that had the focus is gone.
  expect(document.activeElement.textContent).toBe('Update status')
})

test('asks for a resolution note before anything is sent', async () => {
  const requests = openForSupport(IN_PROGRESS)
  await resolveWith('   ')

  const note = screen.getByLabelText('Resolution note')
  expect(note.getAttribute('aria-invalid')).toBe('true')
  expect(document.activeElement).toBe(note)
  expect(calls(requests, CHANGE)).toHaveLength(0)
})

test('resolves a ticket with its note', async () => {
  let isResolved = false
  const requests = openForSupport(IN_PROGRESS, {
    [HISTORY]: () => (isResolved ? [STARTED, FINISHED] : [STARTED]),
    [CHANGE]: () => {
      isResolved = true
      return RESOLVED
    },
  })
  await resolveWith('Reinstalled the client.')

  expect(await screen.findByText('In Progress to Resolved')).toBeTruthy()
  expect(screen.getByRole('status').textContent).toContain('Ticket 0021 is now Resolved')
  expect(calls(requests, CHANGE).map((r) => r.body)).toEqual([
    { status: 'Resolved', resolution_note: 'Reinstalled the client.' },
  ])
})

test('sends a change only once when the button is clicked twice', async () => {
  const requests = openForSupport(ticket(), { [CHANGE]: () => new Promise(() => {}) })
  const start = await button('Move to In Progress')
  fireEvent.click(start)
  fireEvent.click(start)

  await waitFor(() => expect(calls(requests, CHANGE)).toHaveLength(1))
})

test('shows why the API refuses a change and loads the current ticket', async () => {
  let isChanged = false
  openForSupport(() => (isChanged ? IN_PROGRESS : ticket()), {
    [CHANGE]: () => {
      isChanged = true
      return problem(409, 'invalid_transition', 'The ticket is In Progress. It can only be resolved.')
    },
  })
  fireEvent.click(await button('Move to In Progress'))
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('The ticket is In Progress. It can only be resolved.')

  fireEvent.click(within(alert).getByRole('button', { name: 'Reload ticket' }))

  expect(await screen.findByLabelText('Resolution note')).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('keeps the note when resolving fails', async () => {
  openForSupport(IN_PROGRESS, {
    [CHANGE]: problem(503, 'frappe_unavailable', 'Frappe cannot be reached. Nothing was saved.'),
  })
  await resolveWith('Reinstalled the client.')

  expect((await screen.findByRole('alert')).textContent).toContain('Nothing was saved.')
  expect(screen.getByLabelText('Resolution note').value).toBe('Reinstalled the client.')
})

test('shows what the API says about the note beside the note', async () => {
  openForSupport(IN_PROGRESS, {
    [CHANGE]: problem(422, 'validation_error', 'A resolution note is needed.', {
      resolution_note: 'This field is required.',
    }),
  })
  await resolveWith('\u200b')

  expect(await screen.findByText('This field is required.')).toBeTruthy()
  expect(screen.getByLabelText('Resolution note').getAttribute('aria-invalid')).toBe('true')
})

test('asks to reload first when the outcome of a change is not known', async () => {
  openForSupport(ticket(), {
    [CHANGE]: problem(504, 'outcome_unknown', 'Frappe did not answer in time.'),
  })
  fireEvent.click(await button('Move to In Progress'))

  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('It is not known whether this was saved')
  expect(within(alert).getByRole('button', { name: 'Reload ticket' })).toBeTruthy()
})

test('tells the history from the creation to the resolution', async () => {
  openTicket(RESOLVED, { [HISTORY]: [STARTED, FINISHED] })

  await screen.findByText('In Progress to Resolved')
  const [created, started, finished] = within(
    screen.getByRole('region', { name: 'History' }),
  ).getAllByRole('listitem')
  expect(created.textContent).toMatch(/Ticket created.*20 Dec 2026/)
  expect(started.textContent).toMatch(/Open to In Progress.*21 Dec 2026.*by Administrator/)
  expect(finished.textContent).toMatch(/In Progress to Resolved.*22 Dec 2026.*by Campus Helpdesk API/)
  expect(finished.textContent).toContain('Reinstalled the client.')
})

test('shows the ticket even if its history cannot be loaded', async () => {
  let isDown = true
  openTicket(ticket(), {
    [HISTORY]: () => (isDown ? problem(504, 'frappe_timeout', 'Frappe is slow.') : [STARTED]),
  })
  await screen.findByRole('heading', { level: 1 })
  expect((await screen.findByRole('alert')).textContent).toContain('Frappe is slow.')

  isDown = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('Open to In Progress')).toBeTruthy()
})

test('says so when a ticket does not exist', async () => {
  openTicket(problem(404, 'ticket_not_found', 'There is no such ticket.'), {
    [HISTORY]: problem(404, 'ticket_not_found', 'There is no such ticket.'),
  })

  expect(await screen.findByRole('heading', { level: 1, name: 'Ticket not found' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'All tickets' })).toBeTruthy()
})

test('can try again when a ticket cannot be loaded', async () => {
  let isDown = true
  openTicket(() => (isDown ? problem(503, 'frappe_unavailable', 'Frappe cannot be reached.') : ticket()))
  expect(await screen.findByText(/Frappe cannot be reached/)).toBeTruthy()

  isDown = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('heading', { level: 1, name: /VPN client/ })).toBeTruthy()
})

test('shows every step of the support team while the page is open', async () => {
  fakeInterval()
  let step = 0
  const requests = openTicket(() => [ticket(), IN_PROGRESS, RESOLVED][step], {
    [HISTORY]: () => [STARTED, FINISHED].slice(0, step),
  })
  const status = async () => (await screen.findByRole('heading', { level: 1 })).nextSibling.textContent
  expect(await status()).toBe('Open')

  step = 1
  await nextRefresh()
  expect(await status()).toBe('In Progress')
  expect(await screen.findByText('Open to In Progress')).toBeTruthy()

  step = 2
  await nextRefresh()
  expect(await status()).toBe('Resolved')
  expect(await screen.findByText('In Progress to Resolved')).toBeTruthy()
  const resolution = screen.getByRole('heading', { name: 'Resolution' }).nextSibling
  expect(resolution.textContent).toBe('Reinstalled the client.')

  // The history is loaded with the page and after each change, not every few seconds.
  await nextRefresh()
  expect(calls(requests, TICKET)).toHaveLength(4)
  expect(calls(requests, HISTORY)).toHaveLength(3)
})

test('shows a note only once the ticket is resolved', async () => {
  openTicket({ ...IN_PROGRESS, resolution_note: 'Half a sentence' })
  await screen.findByRole('heading', { level: 1 })

  expect(screen.queryByText('Half a sentence')).toBeNull()
})

test('says that newer data cannot be loaded, and recovers without help', async () => {
  fakeInterval()
  let isDown = false
  openTicket(() => (isDown ? problem(503, 'frappe_unavailable', 'Frappe cannot be reached.') : ticket()))
  await screen.findByRole('heading', { level: 1 })

  isDown = true
  await nextRefresh()
  expect((await screen.findByRole('alert')).textContent).toContain('Frappe cannot be reached.')
  expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('VPN client')

  isDown = false
  await nextRefresh()
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
})

test('does not keep asking for a ticket that does not exist', async () => {
  fakeInterval()
  const requests = openTicket(problem(404, 'ticket_not_found', 'There is no such ticket.'))
  await screen.findByRole('heading', { name: 'Ticket not found' })

  await nextRefresh()

  expect(calls(requests, TICKET)).toHaveLength(1)
})

test('shows a change made in Frappe when the user returns to the browser tab', async () => {
  let isResolved = false
  openTicket(() => (isResolved ? RESOLVED : IN_PROGRESS), {
    [HISTORY]: () => (isResolved ? [STARTED, FINISHED] : [STARTED]),
  })
  await screen.findByText('Open to In Progress')

  isResolved = true
  returnToTab()

  expect(await screen.findByText('In Progress to Resolved')).toBeTruthy()
  expect(await screen.findByRole('heading', { name: 'Resolution' })).toBeTruthy()
})

test('keeps a note that is being written when newer data arrives', async () => {
  fakeInterval()
  const requests = openForSupport(IN_PROGRESS)
  const note = await screen.findByLabelText('Resolution note')
  fireEvent.change(note, { target: { value: 'Reinst' } })

  await nextRefresh()

  await waitFor(() => expect(calls(requests, TICKET)).toHaveLength(2))
  expect(screen.getByLabelText('Resolution note').value).toBe('Reinst')
})

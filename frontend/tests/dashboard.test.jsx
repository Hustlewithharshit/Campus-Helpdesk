import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import {
  calls,
  fakeApi,
  fakeInterval,
  nextRefresh,
  open,
  OPTIONS,
  problem,
  ticket,
} from './fakeApi.jsx'

const LIST = 'GET /api/tickets'

async function row(title) {
  return (await screen.findByRole('link', { name: title })).closest('tr')
}

test('shows what is needed to recognise a ticket', async () => {
  fakeApi({ [LIST]: [ticket({ status: 'In Progress' })] })
  open('/')

  const cells = within(await row('VPN client closes on start'))
  expect(cells.getByText('0021')).toBeTruthy()
  expect(cells.getByText('Performance')).toBeTruthy()
  expect(cells.getByText('asha@campus.example')).toBeTruthy()
  expect(cells.getByText('In Progress')).toBeTruthy()
  expect(cells.getByText(/20 Dec 2026/)).toBeTruthy()
  expect(cells.getByRole('link').getAttribute('href')).toBe('/tickets/0021')
})

test('keeps the order of the API, which is newest first', async () => {
  fakeApi({ [LIST]: [ticket({ id: '3', title: 'Third' }), ticket({ id: '2', title: 'Second' })] })
  open('/')

  await row('Third')
  const titles = screen.getAllByRole('row').slice(1).map((r) => within(r).getByRole('link').textContent)
  expect(titles).toEqual(['Third', 'Second'])
})

test('shows a ticket that Helpdesk stored without category or requester', async () => {
  fakeApi({ [LIST]: [ticket({ category: null, requester_email: null, status: 'Closed' })] })
  open('/')

  const cells = within(await row('VPN client closes on start'))
  expect(cells.getByText('Uncategorised')).toBeTruthy()
  expect(cells.getByText('No requester')).toBeTruthy()
  expect(cells.getByText('Closed')).toBeTruthy()
})

test('shows the resolution note of a resolved ticket', async () => {
  fakeApi({ [LIST]: [ticket({ status: 'Resolved', resolution_note: 'Reinstalled.\nWorks now.' })] })
  open('/')

  const note = within(await row('VPN client closes on start')).getByText(/Reinstalled/)
  expect(note.textContent).toBe('Reinstalled.\nWorks now.')
})

test('shows a note only once the ticket is resolved', async () => {
  // In Helpdesk, an agent writes the note first and changes the status afterwards.
  fakeApi({ [LIST]: [ticket({ status: 'In Progress', resolution_note: 'Half a sentence' })] })
  open('/')

  expect(within(await row('VPN client closes on start')).queryByText(/Half a/)).toBeNull()
})

test('shows changes made in Frappe while the list is open', async () => {
  fakeInterval()
  let shown = ticket()
  const requests = fakeApi({ [LIST]: () => [shown] })
  open('/')
  expect(within(await row('VPN client closes on start')).getByText('Open')).toBeTruthy()

  shown = ticket({ status: 'In Progress' })
  await nextRefresh()
  expect(within(await row('VPN client closes on start')).getByText('In Progress')).toBeTruthy()

  shown = ticket({ status: 'Resolved', resolution_note: 'Reinstalled the client.' })
  await nextRefresh()
  const cells = within(await row('VPN client closes on start'))
  expect(cells.getByText('Resolved')).toBeTruthy()
  expect(cells.getByText('Reinstalled the client.')).toBeTruthy()
  expect(calls(requests, LIST)).toHaveLength(3)
})

test('keeps the filters when it asks for newer tickets', async () => {
  fakeInterval()
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/?status=Open')
  await row('VPN client closes on start')

  await nextRefresh()

  expect(calls(requests, LIST).map((r) => r.query)).toEqual([{ status: 'Open' }, { status: 'Open' }])
})

test('does not ask for newer tickets while the browser tab is hidden', async () => {
  fakeInterval()
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/')
  await row('VPN client closes on start')

  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  await nextRefresh()
  visibility.mockRestore()

  expect(calls(requests, LIST)).toHaveLength(1)
})

test('filters by status and keeps the category', async () => {
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/?category=Licensing')
  await screen.findByRole('option', { name: 'In Progress' })

  fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'In Progress' } })

  await waitFor(() =>
    expect(calls(requests, LIST).at(-1).query).toEqual({ status: 'In Progress', category: 'Licensing' }),
  )
})

test('filters by category and keeps the status', async () => {
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/?status=Open')
  await screen.findByRole('option', { name: 'Licensing' })

  fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Licensing' } })

  await waitFor(() =>
    expect(calls(requests, LIST).at(-1).query).toEqual({ status: 'Open', category: 'Licensing' }),
  )
})

test('changes one filter at a time', async () => {
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/')
  await screen.findByRole('option', { name: 'Licensing' })

  fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Licensing' } })
  await waitFor(() => expect(calls(requests, LIST).at(-1).query).toEqual({ category: 'Licensing' }))
  fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'Resolved' } })

  await waitFor(() =>
    expect(calls(requests, LIST).at(-1).query).toEqual({ category: 'Licensing', status: 'Resolved' }),
  )
})

test('starts with the filters of the address, so that a list can be reloaded and shared', async () => {
  const requests = fakeApi({ [LIST]: [ticket()] })
  open('/?status=Resolved&category=Licensing')

  await row('VPN client closes on start')
  expect(calls(requests, LIST).map((r) => r.query)).toEqual([
    { status: 'Resolved', category: 'Licensing' },
  ])
  expect(screen.getByLabelText('Category').value).toBe('Licensing')
  expect(screen.getByLabelText('Status').value).toBe('Resolved')
})

test('says that it is loading', async () => {
  fakeApi({ [LIST]: () => new Promise(() => {}) })
  open('/')

  expect(await screen.findByText('Loading tickets')).toBeTruthy()
})

test('invites to create the first ticket when there is none', async () => {
  fakeApi({ [LIST]: [] })
  open('/')

  const heading = await screen.findByRole('heading', { name: 'No tickets yet' })
  const link = within(heading.parentElement).getByRole('link', { name: 'New ticket' })
  expect(link.getAttribute('href')).toBe('/tickets/new')
})

test('offers to clear the filters when nothing matches', async () => {
  const requests = fakeApi({ [LIST]: ({ query }) => (query.status ? [] : [ticket()]) })
  open('/?status=Resolved&category=Licensing')

  const heading = await screen.findByRole('heading', { name: 'No tickets match these filters' })
  fireEvent.click(within(heading.parentElement).getByRole('link', { name: 'Clear filters' }))

  await row('VPN client closes on start')
  expect(calls(requests, LIST).at(-1).query).toEqual({})
})

test('shows one error for an outage and loads everything again on request', async () => {
  let isDown = true
  const down = () => problem(503, 'frappe_unavailable', 'Frappe cannot be reached.')
  fakeApi({
    [LIST]: () => (isDown ? down() : [ticket()]),
    'GET /api/options': () => (isDown ? down() : OPTIONS),
  })
  open('/')
  expect((await screen.findAllByRole('alert')).map((alert) => alert.textContent)).toEqual([
    expect.stringContaining('Frappe cannot be reached.'),
  ])

  isDown = false
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  await row('VPN client closes on start')
  expect(await screen.findByRole('option', { name: 'Licensing' })).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('explains a filter that does not exist', async () => {
  fakeApi({
    [LIST]: problem(422, 'validation_error', 'Please correct the highlighted fields.', {
      status: 'Choose one of these: Open, In Progress or Resolved.',
    }),
  })
  open('/?status=Broken')

  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('Choose one of these: Open, In Progress or Resolved.')
  // Trying again would not help.
  expect(within(alert).queryByRole('button')).toBeNull()
  expect(within(alert).getByRole('link', { name: 'Show all tickets' }).getAttribute('href')).toBe('/')
})

test('tells screen readers what a filter has found', async () => {
  const found = { Open: [ticket(), ticket({ id: '0020' })], Resolved: [] }
  fakeApi({ [LIST]: ({ query }) => found[query.status] ?? [ticket()] })
  const { container } = open('/')
  const heard = () => container.querySelector('[aria-live]').textContent
  await waitFor(() => expect(heard()).toBe('1 ticket shown'))

  await screen.findByRole('option', { name: 'Open' })
  const choose = (value) => fireEvent.change(screen.getByLabelText('Status'), { target: { value } })
  choose('Open')
  await waitFor(() => expect(heard()).toBe('2 tickets shown'))
  choose('Resolved')
  await waitFor(() => expect(heard()).toBe('No tickets found'))
})

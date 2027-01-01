import { fireEvent, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import { calls, fakeApi, open, returnToTab, ticket } from './fakeApi.jsx'

test('leads from the list to the form and back', async () => {
  fakeApi({ 'GET /api/tickets': [ticket()] })
  open('/')

  fireEvent.click(await screen.findByRole('link', { name: 'New ticket' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'New ticket' })).toBeTruthy()

  fireEvent.click(screen.getByRole('link', { name: 'Campus Helpdesk' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Tickets' })).toBeTruthy()
})

test.each(['/', '/tickets/new', '/tickets/0021'])(
  'does not lead from %s to the support page',
  async (address) => {
    fakeApi({
      'GET /api/tickets': [ticket()],
      'GET /api/tickets/0021': ticket(),
      'GET /api/tickets/0021/history': [],
    })
    open(address)
    await screen.findByRole('heading', { level: 1 })
    await waitFor(() => expect(screen.queryByText(/^Loading/)).toBeNull())

    const addresses = screen.getAllByRole('link').map((link) => link.getAttribute('href'))
    expect(addresses.filter((href) => href.includes('support'))).toEqual([])
  },
)

test('shows new tickets in the list when the user returns to the browser tab', async () => {
  let tickets = []
  fakeApi({ 'GET /api/tickets': () => tickets })
  open('/')
  await screen.findByText('No tickets yet')

  tickets = [ticket()]
  returnToTab()

  expect(await screen.findByRole('link', { name: 'VPN client closes on start' })).toBeTruthy()
})

test('loads the categories once for all pages', async () => {
  const requests = fakeApi({ 'GET /api/tickets': [ticket()] })
  open('/')

  fireEvent.click(await screen.findByRole('link', { name: 'New ticket' }))
  await screen.findByRole('option', { name: 'Licensing' })

  expect(calls(requests, 'GET /api/options')).toHaveLength(1)
})

test('moves the focus to the new so that keyboard and screen reader users start there', async () => {
  fakeApi({ 'GET /api/tickets': [] })
  open('/')
  await screen.findByRole('heading', { level: 1, name: 'Tickets' })
  expect(document.activeElement).toBe(document.body)

  fireEvent.click(screen.getAllByRole('link', { name: 'New ticket' })[0])

  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('main')))
})

test('names each page in the browser tab', async () => {
  fakeApi({ 'GET /api/tickets': [] })
  open('/tickets/new')

  await waitFor(() => expect(document.title).toBe('New ticket - Campus Helpdesk'))
})

test('says so when an address does not exist', async () => {
  fakeApi()
  open('/nowhere')

  expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'All tickets' }).getAttribute('href')).toBe('/')
})

test('explains an answer that it cannot use, instead of showing an empty page', async () => {
  // For example because another program answers at the address of the Python API.
  const report = vi.spyOn(console, 'error').mockImplementation(() => {})
  let answer = {}
  fakeApi({ 'GET /api/tickets': () => answer })
  open('/')

  expect(
    await screen.findByRole('heading', { level: 1, name: 'This page could not be shown' }),
  ).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Reload page' })).toBeTruthy()
  // The cause is not hidden: React reports it in the console.
  expect(report).toHaveBeenCalled()

  // The rest of the application still works.
  answer = [ticket()]
  fireEvent.click(screen.getByRole('link', { name: 'New ticket' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'New ticket' })).toBeTruthy()
  fireEvent.click(screen.getByRole('link', { name: 'Campus Helpdesk' }))
  expect(await screen.findByRole('link', { name: 'VPN client closes on start' })).toBeTruthy()
  report.mockRestore()
})

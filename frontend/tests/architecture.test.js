/* React talks only to the Python API and knows neither the address of Frappe nor a key for it. */

import { expect, test, vi } from 'vitest'

import * as api from '../src/api.js'
import { json } from './fakeApi.jsx'

const SOURCES = Object.entries(
  import.meta.glob('../src/**/*.{js,jsx}', { query: '?raw', import: 'default', eager: true }),
)

test('only api.js makes requests', () => {
  const makesRequests = /\bfetch\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon/
  const files = SOURCES.filter(([, code]) => makesRequests.test(code)).map(([file]) => file)

  expect(files).toEqual(['../src/api.js'])
})

test('every request goes to /api on the server that delivered the page', async () => {
  const urls = []
  vi.stubGlobal('fetch', async (url) => {
    urls.push(url)
    return json({})
  })

  await api.getOptions()
  await api.listTickets({ status: 'Open' })
  await api.getTicket('0021')
  await api.getHistory('0021')
  await api.createTicket({})
  await api.changeStatus('0021', 'In Progress')

  expect(urls).toHaveLength(6)
  for (const url of urls) expect(url).toMatch(/^\/api\/(tickets|options)/)
})

test('no source file contains an address of a server or a key', () => {
  for (const [file, code] of SOURCES) {
    expect(code, file).not.toMatch(/https?:\/\/|api_key|api_secret|authorization/i)
  }
})

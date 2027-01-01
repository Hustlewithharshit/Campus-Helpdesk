import { act, fireEvent, render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import App from '../src/App.jsx'
import { REFRESH_INTERVAL } from '../src/useAutoRefresh.js'

/*
 * Stands in for the Python API. Only the network is replaced: the tests run the whole interface,
 * including api.js. The answers have the shape that backend/app/schemas.py defines.
 */

export const OPTIONS = {
  statuses: ['Open', 'In Progress', 'Resolved'],
  categories: ['Account Access', 'Licensing', 'Performance'],
}

export function ticket(changes = {}) {
  return {
    id: '0021',
    title: 'VPN client closes on start',
    description: 'It opens and closes.\nSince Monday.',
    category: 'Performance',
    requester_email: 'asha@campus.example',
    status: 'Open',
    resolution_note: null,
    allowed_statuses: ['In Progress'],
    created_at: '2026-12-20T10:30:00+05:30',
    updated_at: '2026-12-20T10:30:00+05:30',
    ...changes,
  }
}

export function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export function problem(status, code, message, fields = {}) {
  return json({ error: { code, message, fields } }, status)
}

/*
 * `answers` maps "GET /api/tickets" to a body, a Response, or a function that gets the request.
 * Returns the list of requests, in the order in which they were made.
 */
export function fakeApi(answers = {}) {
  const all = { 'GET /api/options': OPTIONS, ...answers }
  const requests = []

  vi.stubGlobal('fetch', async (url, { method = 'GET', body, signal } = {}) => {
    const { pathname, searchParams } = new URL(url, 'http://localhost')
    const request = {
      call: `${method} ${pathname}`,
      query: Object.fromEntries(searchParams),
      body: body && JSON.parse(body),
      signal,
    }
    requests.push(request)

    const answer = all[request.call]
    if (answer === undefined) throw new Error(`The test did not expect ${request.call}`)
    const result = typeof answer === 'function' ? await answer(request) : answer
    signal?.throwIfAborted()
    return result instanceof Response ? result.clone() : json(result)
  })

  return requests
}

export function calls(requests, call) {
  return requests.filter((request) => request.call === call)
}

/**
 * Lets the open page ask for newer data once, without waiting for it. Call fakeInterval() before the
 * page is opened. Only setInterval is replaced, so that everything else runs as usual.
 */
export function fakeInterval() {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
}

export async function nextRefresh() {
  await act(() => vi.advanceTimersByTimeAsync(REFRESH_INTERVAL))
}

/** What the browser reports when the user comes back from another tab. */
export function returnToTab() {
  fireEvent(document, new Event('visibilitychange'))
}

export function open(address) {
  return render(
    <MemoryRouter initialEntries={[address]}>
      <App />
    </MemoryRouter>,
  )
}

/*
 * frappe/resolution_note.js is not part of this interface. Helpdesk runs it on its own ticket page.
 * It is tested here because this is where the project tests JavaScript. The page below has the
 * parts of Helpdesk's page that the script uses, with the same markup.
 */

import { readFileSync } from 'node:fs'

import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

const SCRIPT = readFileSync('../frappe/resolution_note.js', 'utf-8')
const STATUSES = ['Open', 'Replied', 'In Progress', 'Resolved', 'Closed']
const REFUSED = { messages: ['Frappe says no.'] }

let statuses

beforeEach(() => {
  statuses = STATUSES.map((label_agent) => ({ label_agent, enabled: 1 }))
  window.history.replaceState(null, '', '/helpdesk/tickets/0021')
})

afterEach(() => {
  window.campusTicketPage?.disconnect()
  document.body.replaceChildren()
})

/** Helpdesk's page: the status with its menu, the menu for more actions, and the tabs. */
function drawPage(status) {
  document.body.innerHTML = `
    <div id="app">
      <div id="app-header"><div>
        <button data-slot="trigger" aria-haspopup="menu"><svg><circle /></svg><span>${status}</span></button>
        <button data-slot="trigger" aria-label="More actions"></button>
      </div></div>
      <main><div data-orientation="horizontal"><div>
        <div data-slot="tab-list" data-orientation="horizontal">Activity</div>
      </div></div></main>
    </div>`
  const stores = new Map([['ticketStatus', { statuses: { data: statuses } }]])
  document.getElementById('app').__vue_app__ = {
    config: { globalProperties: { $pinia: { _s: stores } } },
  }
}

/** Runs the script as Helpdesk does when an agent opens a ticket. */
function openTicket(status, note = null, call = vi.fn()) {
  drawPage(status)
  const doc = { name: '0021', status, resolution_details: note }
  const router = { go: vi.fn() } // go(0) loads the page again, like F5
  const context = { doc, call, router, $dialog: vi.fn(showDialog), toast: { error: vi.fn() } }
  const run = () => new Function(`${SCRIPT}\nreturn setupForm`)()(context).actions
  return { ...context, run, actions: run() }
}

/** A stand-in for Helpdesk's dialog, which puts `html` into the page as it is. */
function showDialog({ title, message, html, actions }) {
  const dialog = document.createElement('div')
  dialog.setAttribute('role', 'dialog')
  dialog.innerHTML = `<h1>${title}</h1><p>${message}</p>${html}`
  for (const { label, onClick } of actions) {
    const button = document.createElement('button')
    button.textContent = label
    button.onclick = () => onClick({ close: () => dialog.remove() })
    dialog.append(button)
  }
  document.body.append(dialog)
}

function resolve(note) {
  const page = openTicket('In Progress', note?.saved, note?.call)
  page.actions[0].onClick()
  return page
}

const textBox = () => screen.getByLabelText('Resolution note')
const confirm = () => fireEvent.click(screen.getByRole('button', { name: 'Confirm Resolution' }))

function write(text) {
  fireEvent.change(textBox(), { target: { value: text } })
  confirm()
}

test.each([
  ['Open', ['Start Progress']],
  ['In Progress', ['Resolve Ticket']],
  ['Resolved', []],
  ['Closed', []],
  ['Replied', []],
])('offers a ticket that is %s only the next step', (status, labels) => {
  const { actions } = openTicket(status, status === 'Resolved' ? 'Restarted it' : null)

  expect(actions.map((action) => action.label)).toEqual(labels)
})

test('shows the status as a label without a menu, also after Helpdesk has drawn it again', async () => {
  openTicket('Open')
  const status = () => document.querySelector('#app-header button')
  expect(status().textContent).toBe('Open')
  expect(status().disabled).toBe(true)
  expect(status().hasAttribute('aria-haspopup')).toBe(false)
  expect(screen.getByLabelText('More actions').style.display).toBe('none')

  drawPage('Open')
  await waitFor(() => expect(status().disabled).toBe(true))
})

test('offers no status in the command palette while a ticket is open', async () => {
  openTicket('Open')
  expect(statuses.map((status) => status.enabled)).toEqual([0, 0, 0, 0, 0])

  const palette = document.createElement('div')
  palette.innerHTML = ['Change status…', 'Change priority…', 'Merge ticket']
    .map((title) => `<div data-slot="command-palette-item">${title}</div>`)
    .join('')
  document.body.append(palette)
  await waitFor(() => expect(palette.children[0].style.display).toBe('none'))
  expect(palette.children[1].style.display).toBe('')
  expect(palette.children[2].style.display).toBe('none')

  // The ticket list needs the statuses for its filter.
  window.history.replaceState(null, '', '/helpdesk/tickets')
  drawPage('Open')
  await waitFor(() => expect(statuses.map((status) => status.enabled)).toEqual([1, 1, 1, 1, 1]))
  expect(document.querySelector('#app-header button').disabled).toBe(false)
})

test('starts progress with one request and then loads the page again', async () => {
  const call = vi.fn().mockResolvedValue({})
  const { actions, router } = openTicket('Open', null, call)

  actions[0].onClick()
  actions[0].onClick()

  await waitFor(() => expect(router.go).toHaveBeenCalledExactlyOnceWith(0))
  actions[0].onClick() // the old page is still there for a moment
  expect(call).toHaveBeenCalledExactlyOnceWith('frappe.client.set_value', {
    doctype: 'HD Ticket',
    name: '0021',
    fieldname: { status: 'In Progress' },
  })
})

test('says why progress could not be started', async () => {
  const { actions, router, toast } = openTicket('Open', null, vi.fn().mockRejectedValue(REFUSED))

  await actions[0].onClick()

  expect(toast.error.mock.calls[0][0]).toContain('Frappe says no.')
  expect(router.go).not.toHaveBeenCalled()
})

test('saves note and status together, so that a failure cannot leave only one of them', async () => {
  const call = vi.fn().mockResolvedValue({})
  const { router } = resolve({ call })

  write('  Restarted it.  ')

  await waitFor(() => expect(router.go).toHaveBeenCalledExactlyOnceWith(0))
  expect(call).toHaveBeenCalledExactlyOnceWith('frappe.client.set_value', {
    doctype: 'HD Ticket',
    name: '0021',
    fieldname: { resolution_details: 'Restarted it.', status: 'Resolved' },
  })
})

test('puts the cursor into the text box, and Cancel changes nothing', async () => {
  const { call } = resolve()
  await waitFor(() => expect(document.activeElement).toBe(textBox()))

  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(screen.queryByRole('dialog')).toBeNull()
  expect(call).not.toHaveBeenCalled()
})

test.each(['', '   \n\t', '\u200b\u00a0'])('refuses a blank note', (blank) => {
  const { call } = resolve()

  write(blank)

  expect(call).not.toHaveBeenCalled()
  expect(screen.getByRole('alert').textContent).toBe('Enter a resolution note.')
  expect(document.activeElement).toBe(textBox())
})

test('sends a note once, however often the button is pressed', async () => {
  let answer
  const call = vi.fn(() => new Promise((done) => (answer = done)))
  const { router } = resolve({ call })

  write('Restarted it.')
  confirm()
  confirm()
  answer({})
  await waitFor(() => expect(router.go).toHaveBeenCalledOnce())
  confirm()

  expect(call).toHaveBeenCalledOnce()
})

test('stays open with the text if Frappe refuses, and can be tried again', async () => {
  const call = vi.fn().mockRejectedValueOnce(REFUSED).mockResolvedValue({})
  const { router } = resolve({ call })

  write('Restarted it.')
  await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Frappe says no.'))
  expect(textBox().value).toBe('Restarted it.')
  expect(router.go).not.toHaveBeenCalled()

  confirm()
  await waitFor(() => expect(router.go).toHaveBeenCalledOnce())
})

test('a note that was saved before can be read, but not changed', async () => {
  const call = vi.fn().mockResolvedValue({})
  const { router } = resolve({ saved: 'Restarted it.', call })
  expect(textBox().value).toBe('Restarted it.')
  expect(textBox().readOnly).toBe(true)

  confirm()

  await waitFor(() => expect(router.go).toHaveBeenCalledOnce())
  expect(call.mock.calls[0][1].fieldname).toEqual({ status: 'Resolved' })
})

test('shows every character of the saved note as text that cannot be edited', async () => {
  const note = 'Set <timeout> to < 5 & "restarted".\n\nTested  twice.'
  const { call } = resolve()
  write(note)
  const stored = call.mock.calls[0][1].fieldname.resolution_details
  expect(stored).toBe('Set &lt;timeout&gt; to &lt; 5 &amp; "restarted".<br><br>Tested  twice.')

  const { run } = openTicket('Resolved', stored)
  run() // Helpdesk runs the script again when something changes

  const shown = screen.getByRole('region', { name: 'Resolution note' })
  expect(shown.querySelector('p').textContent).toBe(note)
  expect(within(shown).queryByRole('textbox')).toBeNull()
  expect(within(shown).queryByRole('button')).toBeNull()
  // Directly above the tabs with the messages.
  expect(shown.nextElementSibling.dataset.orientation).toBe('horizontal')
})

test('shows a formatted note as plain text and never runs what is in it', () => {
  openTicket(
    'Resolved',
    '<div class="ql-editor"><p>First <b>line</b></p><p>Second &amp; last</p></div>&lt;img src=x onerror=alert(1)&gt;',
  )

  const shown = screen.getByRole('region', { name: 'Resolution note' })
  expect(shown.querySelector('p').textContent).toBe(
    'First line\nSecond & last\n\n<img src=x onerror=alert(1)>',
  )
  expect(document.querySelector('img')).toBeNull()
})

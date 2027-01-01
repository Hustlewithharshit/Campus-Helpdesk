/*
 * The workflow on Helpdesk's ticket page: Open → In Progress → Resolved with a resolution note.
 *
 * Helpdesk normally shows a menu with all its statuses. This script turns that menu into a plain
 * label and offers only the next step, as one button. frappe/configure.py stores this text in
 * Helpdesk as the HD Form Script "Campus Resolution Note". Helpdesk runs setupForm when an agent
 * opens a ticket, and again when the ticket changes.
 *
 * This is only what an agent sees. What is allowed is decided on the server, by ticket_rules.py.
 */
function setupForm({ doc, call, router, $dialog, toast }) {
  const note = toText(doc.resolution_details)
  let isSaving = false

  // Helpdesk draws parts of the page later and again, so the changes to it are repeated then.
  window.campusTicketPage?.disconnect()
  window.campusTicketPage = new MutationObserver(adaptPage)
  window.campusTicketPage.observe(document.body, { childList: true, subtree: true })
  adaptPage()

  const nextStep = {
    Open: { label: 'Start Progress', variant: 'solid', onClick: startProgress },
    'In Progress': { label: 'Resolve Ticket', variant: 'solid', onClick: openDialog },
  }[doc.status]
  return { actions: nextStep ? [nextStep] : [] }

  // The two steps

  /** Saves once, then loads the page again. If that fails, `onFailed` gets the reason. */
  async function save(values, onFailed) {
    if (isSaving) return
    isSaving = true // and stays so after success, because the old page is there for a moment
    try {
      const ticket = { doctype: 'HD Ticket', name: doc.name }
      await call('frappe.client.set_value', { ...ticket, fieldname: values })
      router.go(0)
    } catch (error) {
      isSaving = false
      onFailed(error.messages?.join(' ') || error.message)
    }
  }

  function startProgress() {
    return save({ status: 'In Progress' }, (reason) =>
      toast.error(`The status was not changed. ${reason}`),
    )
  }

  function openDialog() {
    $dialog({
      title: 'Resolve Ticket',
      message: note
        ? 'This note is already saved and cannot be changed.'
        : 'What solved the problem? The requester sees this note. It cannot be changed afterwards.',
      html: `
        <textarea id="campus-note" aria-label="Resolution note" rows="6" ${note && 'readonly'} style="
          width: 100%; margin-top: 12px; padding: 8px 10px; border-radius: 8px; font-size: 14px;
          line-height: 1.5; color: var(--ink-gray-8); background: var(--surface-base);
          border: 1px solid var(--outline-gray-3);">${toHtml(note)}</textarea>
        <p id="campus-note-problem" role="alert" style="
          margin-top: 6px; font-size: 14px; color: var(--ink-red-6);"></p>`,
      actions: [
        { label: 'Cancel', onClick: ({ close }) => close() },
        { label: 'Confirm Resolution', variant: 'solid', onClick: resolve },
      ],
    })
    // Helpdesk first puts the cursor on the button that closes the dialog.
    setTimeout(() => document.getElementById('campus-note')?.focus(), 100)
  }

  function resolve() {
    const input = document.getElementById('campus-note')
    const problem = document.getElementById('campus-note-problem')
    const text = input.value.trim()
    if (!/[^\s\p{C}]/u.test(text)) {
      problem.textContent = 'Enter a resolution note.'
      input.focus()
      return
    }

    problem.textContent = ''
    // One request: Frappe saves the note and the status together, or neither of them.
    const newNote = note ? {} : { resolution_details: toHtml(text).replaceAll('\n', '<br>') }
    return save({ ...newNote, status: 'Resolved' }, (reason) => {
      problem.textContent = `The ticket was not resolved. ${reason}`
    })
  }

  // Changes to Helpdesk's page

  function adaptPage() {
    const isOpen = location.pathname.split('/').pop() === doc.name
    offerStatuses(!isOpen)
    if (!isOpen) return
    replaceStatusMenu()
    showNote()
  }

  function replaceStatusMenu() {
    const menus = [...document.querySelectorAll('#app-header button[data-slot="trigger"]')]
    const status = menus.find((button) => button.querySelector('circle')) // its coloured dot
    if (!status) return
    status.disabled = true
    status.removeAttribute('aria-haspopup')
    status.removeAttribute('aria-expanded')
    Object.assign(status.style, { background: 'none', pointerEvents: 'none' })
    const arrow = status.querySelector('span ~ svg')
    if (arrow) arrow.style.display = 'none'

    // "More actions" offers to merge tickets, which would close one of them, and to delete tickets.
    for (const button of menus) {
      if (button !== status && button.parentElement === status.parentElement) {
        button.style.display = 'none'
      }
    }
  }

  /** The command palette (Ctrl+K) offers every enabled status too, also as a filter for the list. */
  function offerStatuses(isOffered) {
    const stores = document.getElementById('app')?.__vue_app__?.config.globalProperties.$pinia?._s
    for (const status of stores?.get('ticketStatus')?.statuses.data ?? []) {
      status.isEnabled ??= status.enabled
      status.enabled = isOffered ? status.isEnabled : 0
    }
    if (isOffered) return
    for (const command of document.querySelectorAll('[data-slot="command-palette-item"]')) {
      if (/^(Change status|Merge ticket)/.test(command.textContent.trim())) {
        command.style.display = 'none'
      }
    }
  }

  function showNote() {
    const shown = document.getElementById('campus-saved-note')
    if (doc.status !== 'Resolved' || !note) return shown?.remove()
    const list = document.querySelector('[data-slot="tab-list"]')
    const tabs = list?.parentElement.closest('[data-orientation]')
    if (shown || !tabs) return

    const section = document.createElement('section')
    section.id = 'campus-saved-note'
    section.setAttribute('aria-label', 'Resolution note')
    section.style.cssText =
      'flex: none; max-height: 40%; overflow-y: auto; padding: 12px 20px; font-size: 14px; ' +
      'line-height: 1.5; border-bottom: 1px solid var(--outline-gray-1); color: var(--ink-gray-8);'
    section.innerHTML = `
      <h2 style="font-weight: 600;">Resolution note</h2>
      <p style="white-space: pre-wrap; overflow-wrap: anywhere;">${toHtml(note)}</p>`
    tabs.before(section)
  }

  // Frappe stores the note as HTML, this page shows plain text.

  function toHtml(text) {
    const element = document.createElement('div')
    element.textContent = text
    return element.innerHTML
  }

  function toText(markup) {
    const { body } = new DOMParser().parseFromString(markup || '', 'text/html')
    body.querySelectorAll('br').forEach((element) => element.replaceWith('\n'))
    body.querySelectorAll('p, div, li').forEach((element) => element.append('\n'))
    return body.textContent.trim()
  }
}

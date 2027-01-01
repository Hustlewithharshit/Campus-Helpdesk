import { useCallback, useRef } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { getHistory, getTicket } from '../api.js'
import DateTime from '../components/DateTime.jsx'
import ErrorNotice from '../components/ErrorNotice.jsx'
import History from '../components/History.jsx'
import StatusBadge from '../components/StatusBadge.jsx'
import StatusForm from '../components/StatusForm.jsx'
import { useApi } from '../useApi.js'
import { useAutoRefresh } from '../useAutoRefresh.js'
import { usePageTitle } from '../usePageTitle.js'
import NotFound from './NotFound.jsx'

/**
 * One ticket with its history. Students follow it here but cannot change it. With `isSupport`, the
 * page also has the form that changes the status.
 */
export default function TicketDetail({ isSupport = false }) {
  const { id } = useParams()
  // The key makes sure that nothing of one ticket, such as a typed note, appears on another.
  return <TicketPage key={id} id={id} isSupport={isSupport} />
}

function TicketPage({ id, isSupport }) {
  const ticket = useApi(useCallback((signal) => getTicket(id, signal), [id]))
  useAutoRefresh(ticket.refresh)
  usePageTitle(isSupport ? `Support, ticket ${id}` : `Ticket ${id}`)

  // 422 means that the number in the address cannot be a ticket number.
  if (ticket.error?.status === 404 || ticket.error?.status === 422) {
    return <NotFound title="Ticket not found">There is no ticket with the number {id}.</NotFound>
  }

  return (
    <>
      <p className="back-link">
        <Link to="/">All tickets</Link>
      </p>
      {isSupport && (
        <p className="support-notice">
          Support page. Students are not led to this address, but no login protects it.
        </p>
      )}
      {ticket.error && (
        <ErrorNotice error={ticket.error} title="The ticket could not be loaded">
          <button type="button" className="button" onClick={ticket.reload}>
            Try again
          </button>
        </ErrorNotice>
      )}
      {!ticket.data && !ticket.error && <p className="loading">Loading ticket</p>}
      {ticket.data && (
        <TicketView ticket={ticket.data}>
          {isSupport && (
            // The answer to a change is the new ticket, so it is not loaded again.
            <StatusSection
              ticket={ticket.data}
              onChanged={ticket.setData}
              onReload={ticket.reload}
            />
          )}
        </TicketView>
      )}
    </>
  )
}

function StatusSection({ ticket, onChanged, onReload }) {
  const navigate = useNavigate()
  const statusHeading = useRef(null)

  function handleChanged(changed) {
    onChanged(changed)
    const message = `Ticket ${changed.id} is now ${changed.status}.`
    navigate('.', { replace: true, state: { message } })
    // The button that was used is gone, so the focus needs a new place.
    statusHeading.current.focus()
  }

  return (
    <section aria-labelledby="status-heading">
      <h2 id="status-heading" ref={statusHeading} tabIndex={-1}>
        Update status
      </h2>
      <StatusForm ticket={ticket} onChanged={handleChanged} onReload={onReload} />
    </section>
  )
}

/** `children` come first in the column beside the description. */
function TicketView({ ticket, children }) {
  return (
    <article>
      <h1 className="ticket-title">
        <span className="ticket-id">{ticket.id}</span> {ticket.title}
      </h1>
      <StatusBadge status={ticket.status} />

      <div className="sheet ticket-sheet">
        <section className="ticket-description" aria-labelledby="description-heading">
          <h2 id="description-heading">Description</h2>
          <p className="user-text">{ticket.description}</p>
          {ticket.status === 'Resolved' && ticket.resolution_note && (
            <>
              <h2 className="resolution-heading">Resolution</h2>
              <p className="user-text">{ticket.resolution_note}</p>
            </>
          )}
        </section>

        <div className="ticket-side">
          {children}
          <section aria-labelledby="details-heading">
            <h2 id="details-heading">Details</h2>
            <dl className="facts">
              <dt>Category</dt>
              <dd>{ticket.category ?? 'Uncategorised'}</dd>
              <dt>Requester</dt>
              <dd>{ticket.requester_email ?? 'No requester'}</dd>
              <dt>Created</dt>
              <dd>
                <DateTime value={ticket.created_at} />
              </dd>
              <dt>Last updated</dt>
              <dd>
                <DateTime value={ticket.updated_at} />
              </dd>
            </dl>
          </section>
        </div>

        <HistorySection ticket={ticket} />
      </div>
    </article>
  )
}

function HistorySection({ ticket: { id, created_at: createdAt, updated_at: updatedAt } }) {
  // Frappe sets a new time with every save, so a new `updatedAt` has to load the history again.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const history = useApi(useCallback((signal) => getHistory(id, signal), [id, updatedAt]))

  return (
    <section className="ticket-history" aria-labelledby="history-heading">
      <h2 id="history-heading">History</h2>
      {history.error && (
        <ErrorNotice error={history.error} title="The history could not be loaded">
          <button type="button" className="button" onClick={history.reload}>
            Try again
          </button>
        </ErrorNotice>
      )}
      {!history.data && !history.error && <p className="loading">Loading history</p>}
      {history.data && !history.error && <History createdAt={createdAt} changes={history.data} />}
    </section>
  )
}

import { useCallback } from 'react'
import { Link, useNavigate, useOutletContext, useSearchParams } from 'react-router'

import { listTickets } from '../api.js'
import ErrorNotice from '../components/ErrorNotice.jsx'
import TicketTable from '../components/TicketTable.jsx'
import { useApi } from '../useApi.js'
import { useAutoRefresh } from '../useAutoRefresh.js'
import { usePageTitle } from '../usePageTitle.js'

/** The ticket list. The filters are in the address, so a list can be reloaded or shared. */
export default function Dashboard() {
  usePageTitle('Tickets')
  const { options } = useOutletContext()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const status = params.get('status') ?? ''
  const category = params.get('category') ?? ''

  const tickets = useApi(
    useCallback((signal) => listTickets({ status, category }, signal), [status, category]),
  )
  useAutoRefresh(tickets.refresh)

  const parts = [tickets, options]
  const error = parts.find((part) => part.error)?.error
  const retry = () => parts.filter((part) => part.error).forEach((part) => part.reload())

  return (
    <>
      <h1>Tickets</h1>

      <div className="filters">
        <Filter
          label="Status"
          all="All statuses"
          choices={options.data?.statuses}
          value={status}
          onChange={(chosen) => navigate(address({ status: chosen, category }))}
        />
        <Filter
          label="Category"
          all="All categories"
          choices={options.data?.categories}
          value={category}
          onChange={(chosen) => navigate(address({ status, category: chosen }))}
        />
      </div>

      <p className="visually-hidden" aria-live="polite">
        {!tickets.isLoading && tickets.data && describe(tickets.data)}
      </p>
      {error && (
        <ErrorNotice
          error={error}
          title={
            tickets.error
              ? 'The tickets could not be loaded'
              : 'The choices for the filters could not be loaded'
          }
        >
          {error.status === 422 ? (
            <Link to="/">Show all tickets</Link>
          ) : (
            <button type="button" className="button" onClick={retry}>
              Try again
            </button>
          )}
        </ErrorNotice>
      )}

      {!tickets.error && !tickets.data && <p className="loading">Loading tickets</p>}
      {!tickets.error && tickets.data && (
        <TicketList
          tickets={tickets.data}
          isLoading={tickets.isLoading}
          isFiltered={Boolean(status || category)}
        />
      )}
    </>
  )
}

function Filter({ label, all, choices, value, onChange }) {
  const id = `filter-${label.toLowerCase()}`
  return (
    <div className="filter">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{all}</option>
        {choices?.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
    </div>
  )
}

/** What screen readers say after a filter was chosen, because the focus stays there. */
function describe({ length }) {
  if (length === 0) return 'No tickets found'
  return `${length} ${length === 1 ? 'ticket' : 'tickets'} shown`
}

function TicketList({ tickets, isLoading, isFiltered }) {
  if (tickets.length === 0) {
    return (
      <div className="empty">
        <h2>{isFiltered ? 'No tickets match these filters' : 'No tickets yet'}</h2>
        {isFiltered ? <Link to="/">Clear filters</Link> : <Link to="/tickets/new">New ticket</Link>}
      </div>
    )
  }
  return <TicketTable tickets={tickets} isLoading={isLoading} />
}

/** The address of the list with these filters. */
function address({ status, category }) {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  if (category) params.set('category', category)
  const query = params.toString()
  return query ? `/?${query}` : '/'
}

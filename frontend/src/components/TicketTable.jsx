import { Link } from 'react-router'

import DateTime from './DateTime.jsx'
import StatusBadge from './StatusBadge.jsx'

/**
 * On a narrow screen the style sheet stacks the cells. That makes browsers forget that this is a
 * table, so the roles are written out.
 */
export default function TicketTable({ tickets, isLoading }) {
  return (
    <table className="ticket-table" role="table" aria-label="Tickets" aria-busy={isLoading}>
      <thead role="rowgroup">
        <tr role="row">
          {['Ticket', 'Title', 'Category', 'Requester', 'Status', 'Created'].map((name) => (
            <th key={name} role="columnheader" scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {tickets.map((ticket) => (
          <tr key={ticket.id} role="row">
            <td role="cell" className="cell-id">
              {ticket.id}
            </td>
            <td role="cell" className="cell-title">
              <Link to={`/tickets/${encodeURIComponent(ticket.id)}`}>{ticket.title}</Link>
              {ticket.status === 'Resolved' && ticket.resolution_note && (
                <p className="cell-note">
                  Resolution: <span>{ticket.resolution_note}</span>
                </p>
              )}
            </td>
            <td role="cell" className="cell-category">
              {ticket.category ?? 'Uncategorised'}
            </td>
            <td role="cell" className="cell-requester">
              {ticket.requester_email ?? 'No requester'}
            </td>
            <td role="cell" className="cell-status">
              <StatusBadge status={ticket.status} />
            </td>
            <td role="cell" className="cell-created">
              <DateTime value={ticket.created_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

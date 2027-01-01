import DateTime from './DateTime.jsx'
import StatusMark, { statusClass } from './StatusMark.jsx'

/** Every change of status, oldest first. */
export default function History({ createdAt, changes }) {
  return (
    <ol className="history">
      <li className={statusClass('Open')}>
        <StatusMark status="Open" />
        <div>
          <p className="history-change">Ticket created</p>
          <p className="history-time">
            <DateTime value={createdAt} />
          </p>
        </div>
      </li>
      {changes.map((entry) => (
        <li key={`${entry.changed_at} ${entry.to_status}`} className={statusClass(entry.to_status)}>
          <StatusMark status={entry.to_status} />
          <div>
            <p className="history-change">
              {entry.from_status} to {entry.to_status}
            </p>
            <p className="history-time">
              <DateTime value={entry.changed_at} /> by {entry.changed_by}
            </p>
            {entry.resolution_note && <p className="quoted-note">{entry.resolution_note}</p>}
          </div>
        </li>
      ))}
    </ol>
  )
}

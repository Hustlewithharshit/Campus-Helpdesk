import StatusMark, { statusClass } from './StatusMark.jsx'

export default function StatusBadge({ status }) {
  return (
    <span className={`status-badge ${statusClass(status)}`}>
      <StatusMark status={status} />
      <span>{status}</span>
    </span>
  )
}

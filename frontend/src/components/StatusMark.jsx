const CLASS_NAMES = { Open: 'open', 'In Progress': 'in-progress', Resolved: 'resolved' }

/** Helpdesk also has statuses of its own, such as Closed. They get a neutral look. */
export function statusClass(status) {
  return `status-${CLASS_NAMES[status] ?? 'other'}`
}

/** An empty, half or full circle. It always stands beside the name of the status. */
export default function StatusMark({ status }) {
  return (
    <svg
      className="status-mark"
      viewBox="0 0 16 16"
      width="16"
      height="16"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="2" />
      {status === 'In Progress' && <path d="M8 1.5a6.5 6.5 0 0 0 0 13z" fill="currentColor" />}
      {status === 'Resolved' && (
        <>
          <circle cx="8" cy="8" r="6.5" fill="currentColor" />
          <path d="m5 8.2 2.1 2.1L11 6.2" fill="none" stroke="#fff" strokeWidth="1.75" />
        </>
      )}
      {!(status in CLASS_NAMES) && <path d="M5 8h6" stroke="currentColor" strokeWidth="2" />}
    </svg>
  )
}

/**
 * Shows an ApiError. `shownFields` names the fields whose messages the page already shows beside
 * the field, so that no message is lost. `children` are the ways to go on.
 */
export default function ErrorNotice({ error, title, shownFields = [], children }) {
  const otherFields = Object.entries(error.fields).filter(([name]) => !shownFields.includes(name))

  return (
    <div className="notice" role="alert">
      <p className="notice-title">
        {error.mayBeSaved ? 'It is not known whether this was saved' : title}
      </p>
      {otherFields.length > 0 ? (
        otherFields.map(([name, message]) => <p key={name}>{message}</p>)
      ) : (
        <p>{error.message}</p>
      )}
      {children && <div className="notice-actions">{children}</div>}
    </div>
  )
}

/**
 * A label, a control and its error message. `as` is the element of the control; all other
 * properties are passed on to it.
 */
export default function Field({ as: Control = 'input', name, label, error, ...rest }) {
  const errorId = `${name}-error`

  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      <Control
        id={name}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        {...rest}
      />
      {error && (
        <p className="field-error" id={errorId}>
          {error}
        </p>
      )}
    </div>
  )
}

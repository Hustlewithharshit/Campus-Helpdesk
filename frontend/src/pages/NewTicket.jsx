import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Link, useNavigate, useOutletContext } from 'react-router'

import { createTicket } from '../api.js'
import ErrorNotice from '../components/ErrorNotice.jsx'
import Field from '../components/Field.jsx'
import { usePageTitle } from '../usePageTitle.js'
import { useSave } from '../useSave.js'
import { checkTicket } from '../validation.js'

const EMPTY = { title: '', description: '', category: '', requester_email: '' }
const FIELDS = Object.keys(EMPTY)

export default function NewTicket() {
  usePageTitle('New ticket')
  const { options } = useOutletContext()
  const navigate = useNavigate()
  const form = useRef(null)
  const [values, setValues] = useState(EMPTY)
  const [errors, setErrors] = useState({})

  const { isSaving, error, save } = useSave(createTicket, {
    onSaved: (ticket) =>
      navigate(`/tickets/${encodeURIComponent(ticket.id)}`, {
        state: { message: `Ticket ${ticket.id} was created.` },
      }),
    onFailed: ({ fields }) => showErrors(fields),
  })

  function showErrors(messages) {
    // The messages have to be there before the focus moves, or screen readers miss them.
    flushSync(() => setErrors(messages))
    const first = FIELDS.find((name) => messages[name])
    if (first) form.current?.elements[first].focus()
  }

  function handleSubmit(event) {
    event.preventDefault()
    const messages = checkTicket(values)
    if (Object.keys(messages).length > 0) showErrors(messages)
    else save(values)
  }

  function field(name) {
    return {
      name,
      value: values[name],
      error: errors[name],
      onChange: (event) => {
        setValues({ ...values, [name]: event.target.value })
        setErrors({ ...errors, [name]: undefined })
      },
    }
  }

  const errorFields = Object.keys(error?.fields ?? {})
  const isShownBesideFields =
    errorFields.length > 0 && errorFields.every((name) => FIELDS.includes(name))

  return (
    <>
      <h1>New ticket</h1>

      {options.error && (
        <ErrorNotice error={options.error} title="The categories could not be loaded">
          <button type="button" className="button" onClick={options.reload}>
            Try again
          </button>
        </ErrorNotice>
      )}

      <form ref={form} className="sheet ticket-form" noValidate onSubmit={handleSubmit}>
        <p className="hint">All fields are required.</p>
        <Field label="Title" {...field('title')} />
        <Field label="Description" as="textarea" rows={7} {...field('description')} />
        <Field label="Category" as="select" {...field('category')}>
          <option value="">Choose a category</option>
          {options.data?.categories.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </Field>
        <Field
          label="Requester email"
          type="email"
          autoComplete="email"
          {...field('requester_email')}
        />

        {error && !isShownBesideFields && (
          <ErrorNotice error={error} title="The ticket was not created" shownFields={FIELDS}>
            {error.mayBeSaved && (
              <Link to="/" target="_blank">
                Open the ticket list in a new tab
              </Link>
            )}
          </ErrorNotice>
        )}

        <div className="form-actions">
          <button type="submit" className="button button-primary" aria-disabled={isSaving}>
            {isSaving ? 'Creating ticket' : 'Create ticket'}
          </button>
          <Link to="/">Cancel</Link>
        </div>
      </form>
    </>
  )
}

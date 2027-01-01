import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import { changeStatus } from '../api.js'
import { useSave } from '../useSave.js'
import { checkNote } from '../validation.js'
import ErrorNotice from './ErrorNotice.jsx'
import Field from './Field.jsx'

const RESOLVED = 'Resolved'

/** Offers the changes that the API allows for this ticket. The rules themselves are in Python. */
export default function StatusForm({ ticket, onChanged, onReload }) {
  const [note, setNote] = useState('')
  const [noteError, setNoteError] = useState(null)
  const noteField = useRef(null)

  const { isSaving, error, save, clearError } = useSave(
    (status, resolutionNote) => changeStatus(ticket.id, status, resolutionNote),
    {
      onSaved: onChanged,
      onFailed: ({ fields }) => fields.resolution_note && showNoteError(fields.resolution_note),
    },
  )

  function showNoteError(message) {
    // The message has to be there before the focus moves, or screen readers miss it.
    flushSync(() => setNoteError(message))
    noteField.current?.focus()
  }

  function handleResolve(event) {
    event.preventDefault()
    const problem = checkNote(note)
    if (problem) showNoteError(problem)
    else save(RESOLVED, note)
  }

  function handleReload() {
    clearError()
    onReload()
  }

  const canResolve = ticket.allowed_statuses.includes(RESOLVED)
  const otherStatuses = ticket.allowed_statuses.filter((status) => status !== RESOLVED)
  const isOnlyAboutNote = error?.fields.resolution_note && canResolve

  return (
    <>
      {error && !isOnlyAboutNote && (
        <ErrorNotice error={error} title="The status was not changed">
          {(error.status === 409 || error.status === 404 || error.mayBeSaved) && (
            <button type="button" className="button" onClick={handleReload}>
              Reload ticket
            </button>
          )}
        </ErrorNotice>
      )}

      {ticket.allowed_statuses.length === 0 && <NoChange status={ticket.status} />}

      {otherStatuses.map((status) => (
        <button
          key={status}
          type="button"
          className="button button-primary"
          aria-disabled={isSaving}
          onClick={() => save(status)}
        >
          {isSaving ? 'Saving' : `Move to ${status}`}
        </button>
      ))}

      {canResolve && (
        <form noValidate onSubmit={handleResolve}>
          <Field
            as="textarea"
            ref={noteField}
            name="resolution_note"
            label="Resolution note"
            rows={5}
            value={note}
            error={noteError}
            onChange={(event) => {
              setNote(event.target.value)
              setNoteError(null)
            }}
          />
          <button type="submit" className="button button-primary" aria-disabled={isSaving}>
            {isSaving ? 'Saving' : 'Resolve ticket'}
          </button>
        </form>
      )}
    </>
  )
}

function NoChange({ status }) {
  return status === RESOLVED ? (
    <p>This ticket is resolved, so its status cannot be changed.</p>
  ) : (
    <p>This status is not part of this workflow, so it cannot be changed here.</p>
  )
}

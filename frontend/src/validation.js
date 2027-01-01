/*
 * Quick hints while filling in a form. The Python API checks everything again and has the last
 * word (backend/app/validation.py), so these rules must never be stricter than the ones there.
 */

const MAX_TITLE = 140
const MAX_TEXT = 5000
// Only the obvious. Whether the address is valid is decided in Python.
const EMAIL = /^[^\s@]+@[^\s@]+$/
const ANGLE_BRACKETS = /<[^\s<>][^>]*>/

/** Returns { field: message } for each field that needs attention. */
export function checkTicket({ title, description, category, requester_email }) {
  return onlyProblems({
    // Python counts several spaces in a title as one.
    title:
      checkText(title.replace(/\s+/g, ' '), 'Enter a title.', MAX_TITLE) ?? checkBrackets(title),
    description: checkText(description, 'Describe the problem.', MAX_TEXT),
    category: category ? null : 'Choose a category.',
    requester_email: checkEmail(requester_email),
  })
}

/** Returns a message, or null if the note can be sent. */
export function checkNote(note) {
  return checkText(note, 'Enter a resolution note.', MAX_TEXT)
}

function checkText(value, messageIfBlank, maximum) {
  const text = value.trim()
  if (!text) return messageIfBlank
  // Counts characters as Python does. An emoji has a length of 2 in JavaScript.
  const { length } = [...text]
  return length > maximum ? `Use at most ${maximum} characters. This has ${length}.` : null
}

function checkBrackets(title) {
  return ANGLE_BRACKETS.test(title)
    ? 'The title cannot contain text in angle brackets, such as <script>. Put it in the description.'
    : null
}

function checkEmail(value) {
  const email = value.trim()
  if (!email) return 'Enter an email address.'
  return EMAIL.test(email) ? null : 'Enter a valid email address, such as asha@campus.example.'
}

function onlyProblems(messages) {
  return Object.fromEntries(Object.entries(messages).filter(([, message]) => message))
}

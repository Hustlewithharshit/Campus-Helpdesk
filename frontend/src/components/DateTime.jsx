// The month as a word, because 03/04 means different days in different countries.
const FORMAT = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

/** A moment in the time zone of the user. */
export default function DateTime({ value }) {
  return <time dateTime={value}>{FORMAT.format(new Date(value))}</time>
}

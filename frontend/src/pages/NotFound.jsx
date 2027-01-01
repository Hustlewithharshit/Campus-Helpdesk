import { Link } from 'react-router'

import { usePageTitle } from '../usePageTitle.js'

export default function NotFound({ title, children }) {
  usePageTitle(title)

  return (
    <div className="page-message">
      <h1>{title}</h1>
      <p>{children}</p>
      <p>
        <Link to="/">All tickets</Link>
      </p>
    </div>
  )
}

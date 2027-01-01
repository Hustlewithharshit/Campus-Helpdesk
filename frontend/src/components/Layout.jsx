import { useEffect, useRef } from 'react'
import { Link, Outlet, useLocation, useNavigationType } from 'react-router'

import { getOptions } from '../api.js'
import { useApi } from '../useApi.js'
import ErrorBoundary from './ErrorBoundary.jsx'
import StatusMark from './StatusMark.jsx'

/** The frame around every page. It loads the statuses and categories once and passes them on. */
export default function Layout() {
  const options = useApi(getOptions)
  const main = useRef(null)
  const { pathname, search } = useLocation()
  const shownPath = useRef(pathname)

  // The browser does this by itself only when it loads a new document.
  useEffect(() => {
    if (shownPath.current === pathname) return
    shownPath.current = pathname
    window.scrollTo(0, 0)
    main.current.focus({ preventScroll: true })
  }, [pathname])

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="site-header-content">
          <Link className="site-name" to="/">
            <StatusMark status="In Progress" />
            Campus Helpdesk
          </Link>
          <Link className="button button-on-dark" to="/tickets/new">
            New ticket
          </Link>
        </div>
      </header>
      <SuccessMessage />
      <main id="main" ref={main} tabIndex={-1}>
        <ErrorBoundary address={pathname + search}>
          <Outlet context={{ options }} />
        </ErrorBoundary>
      </main>
    </>
  )
}

/** A page announces success with navigate(address, { state: { message } }). */
function SuccessMessage() {
  const { state } = useLocation()
  // POP means reloading or going back. The message is old news then.
  const message = useNavigationType() === 'POP' ? null : state?.message

  // The element always exists, because screen readers only announce changes inside it.
  return (
    <div className="success" role="status">
      {message && <p className="success-content">{message}</p>}
    </div>
  )
}

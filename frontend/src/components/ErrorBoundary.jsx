import { Component } from 'react'

/**
 * Without this, React removes everything from the screen if a page cannot be drawn, for example
 * because of an answer in an unexpected form. React reports the cause in the browser's console.
 */
export default class ErrorBoundary extends Component {
  state = { hasFailed: false }

  static getDerivedStateFromError() {
    return { hasFailed: true }
  }

  componentDidUpdate({ address }) {
    // Another page deserves another try.
    if (this.state.hasFailed && address !== this.props.address) this.setState({ hasFailed: false })
  }

  render() {
    if (!this.state.hasFailed) return this.props.children
    return (
      <div className="page-message">
        <h1>This page could not be shown</h1>
        <p>The server sent something unexpected. Check that the Python API is running.</p>
        <button type="button" className="button" onClick={() => window.location.reload()}>
          Reload page
        </button>
      </div>
    )
  }
}

import { useEffect } from 'react'

export const REFRESH_INTERVAL = 5000 // milliseconds

/**
 * Calls `refresh` every few seconds, and at once when the user returns to this browser tab. The
 * support team changes tickets on Frappe's own pages, and nothing tells this page about it. A
 * hidden tab does not ask.
 */
export function useAutoRefresh(refresh) {
  useEffect(() => {
    function refreshIfVisible() {
      if (document.visibilityState === 'visible') refresh()
    }
    const timer = setInterval(refreshIfVisible, REFRESH_INTERVAL)
    document.addEventListener('visibilitychange', refreshIfVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refreshIfVisible)
    }
  }, [refresh])
}

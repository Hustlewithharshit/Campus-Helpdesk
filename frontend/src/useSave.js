import { useEffect, useRef, useState } from 'react'

const IDLE = { isSaving: false, error: null }

/**
 * Sends one change at a time and keeps its error.
 *
 * `onSaved` is not called if the user has left the page in the meantime, because it would pull
 * them back.
 */
export function useSave(send, { onSaved, onFailed }) {
  const [state, setState] = useState(IDLE)
  const isBusy = useRef(false) // unlike `state`, it changes before the page is drawn again
  const isOnPage = useRef(false)

  useEffect(() => {
    isOnPage.current = true
    return () => {
      isOnPage.current = false
    }
  }, [])

  async function save(...values) {
    if (isBusy.current) return
    isBusy.current = true
    setState({ isSaving: true, error: null })
    let result
    try {
      result = await send(...values)
    } catch (error) {
      setState({ isSaving: false, error })
      onFailed?.(error)
      return
    } finally {
      isBusy.current = false
    }
    setState(IDLE)
    if (isOnPage.current) onSaved(result)
  }

  return { ...state, save, clearError: () => setState(IDLE) }
}

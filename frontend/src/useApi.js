import { useCallback, useEffect, useRef, useState } from 'react'

const NOTHING = { request: null, attempt: 0, data: null, error: null }

/**
 * Loads data and keeps track of loading and errors.
 *
 * `request` gets an abort signal and returns a promise. A new function means a new request, so wrap
 * it in useCallback. The last data stays available while newer data loads.
 *
 * `reload` is for the user, who then sees that something loads. `refresh` does the same quietly.
 */
export function useApi(request) {
  const [attempt, setAttempt] = useState(0)
  const [answer, setAnswer] = useState(NOTHING)
  const running = useRef(null) // the AbortController of the request that is on its way

  const stop = useCallback(() => {
    running.current?.abort()
    running.current = null
  }, [])

  const start = useCallback(() => {
    const controller = new AbortController()
    running.current = controller

    function finish(newAnswer) {
      if (controller.signal.aborted) return
      running.current = null
      setAnswer(newAnswer)
    }
    request(controller.signal).then(
      (data) => finish({ request, attempt, data, error: null }),
      (error) => finish(({ data }) => ({ request, attempt, data, error })),
    )
  }, [request, attempt])

  useEffect(() => {
    start()
    return stop
  }, [start, stop])

  const isLoading = answer.request !== request || answer.attempt !== attempt
  const error = isLoading ? null : answer.error
  // The same question would get the same answer: there is no such ticket or filter.
  const isPointless = error?.status === 404 || error?.status === 422

  const reload = useCallback(() => setAttempt((number) => number + 1), [])
  const refresh = useCallback(() => {
    // One request at a time, so that a slow answer is not given up for the next request.
    if (!running.current && !isPointless) start()
  }, [start, isPointless])
  const setData = useCallback(
    (data) => {
      stop() // An answer that is still on its way is older than this data.
      setAnswer({ request, attempt, data, error: null })
    },
    [request, attempt, stop],
  )

  return { data: answer.data, error, isLoading, reload, refresh, setData }
}

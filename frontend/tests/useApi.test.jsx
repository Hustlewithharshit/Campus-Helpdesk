import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'

import { useApi } from '../src/useApi.js'

// A request that the test answers by hand.
function deferred() {
  const request = (signal) => {
    request.signal = signal
    return new Promise((resolve, reject) => Object.assign(request, { resolve, reject }))
  }
  return request
}

test('reports loading, then the data', async () => {
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  expect(result.current).toMatchObject({ isLoading: true, data: null, error: null })

  await act(async () => request.resolve('first'))

  expect(result.current).toMatchObject({ isLoading: false, data: 'first', error: null })
})

test('ignores an answer that arrives after a newer request', async () => {
  // Otherwise a slow answer for the old filter would replace the list for the new one.
  const [slow, fast] = [deferred(), deferred()]
  const { result, rerender } = renderHook(({ request }) => useApi(request), {
    initialProps: { request: slow },
  })
  rerender({ request: fast })
  await act(async () => fast.resolve('new'))
  await act(async () => slow.resolve('old'))

  expect(slow.signal.aborted).toBe(true)
  expect(result.current.data).toBe('new')
})

test('keeps the last data while newer data loads', async () => {
  const [first, second] = [deferred(), deferred()]
  const { result, rerender } = renderHook(({ request }) => useApi(request), {
    initialProps: { request: first },
  })
  await act(async () => first.resolve('first'))
  rerender({ request: second })

  expect(result.current).toMatchObject({ isLoading: true, data: 'first' })
})

test('reports an error and can try again', async () => {
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  await act(async () => request.reject(new Error('down')))
  expect(result.current.error.message).toBe('down')
  expect(result.current.isLoading).toBe(false)

  act(() => result.current.reload())
  expect(result.current).toMatchObject({ isLoading: true, error: null })
  await act(async () => request.resolve('back'))

  await waitFor(() => expect(result.current.data).toBe('back'))
})

test('ignores an answer that is older than the data the page already has', async () => {
  // A ticket is loaded again while its status is being changed. The older answer comes last.
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  await act(async () => request.resolve('old'))
  act(() => result.current.reload())

  act(() => result.current.setData('changed'))
  await act(async () => request.resolve('old'))

  expect(result.current).toMatchObject({ isLoading: false, data: 'changed' })
})

test('refreshes without reporting that it loads', async () => {
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  await act(async () => request.resolve('old'))

  act(() => result.current.refresh())
  expect(result.current).toMatchObject({ isLoading: false, data: 'old' })
  await act(async () => request.resolve('new'))

  expect(result.current).toMatchObject({ isLoading: false, data: 'new' })
})

test('does not refresh while an answer is still on its way', async () => {
  // Otherwise a server that needs longer than the interval would never get to answer.
  const request = vi.fn(deferred())
  const { result } = renderHook(() => useApi(request))

  act(() => result.current.refresh())

  expect(request).toHaveBeenCalledTimes(1)
  expect(request.mock.calls[0][0].aborted).toBe(false)
})

test('refreshes again after an answer that was no longer needed', async () => {
  const request = vi.fn(deferred())
  const { result } = renderHook(() => useApi(request))
  act(() => result.current.setData('changed'))

  act(() => result.current.refresh())

  expect(request).toHaveBeenCalledTimes(2)
})

test('keeps the data when a refresh fails, and reports the error until the next answer', async () => {
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  await act(async () => request.resolve('old'))

  act(() => result.current.refresh())
  await act(async () => request.reject(new Error('down')))
  expect(result.current).toMatchObject({ data: 'old', error: { message: 'down' } })

  act(() => result.current.refresh())
  expect(result.current.error.message).toBe('down')
  await act(async () => request.resolve('new'))
  expect(result.current).toMatchObject({ data: 'new', error: null })
})

test('takes data that the page already has', async () => {
  const request = deferred()
  const { result } = renderHook(() => useApi(request))
  await act(async () => request.resolve('old'))

  act(() => result.current.setData('changed'))

  expect(result.current.data).toBe('changed')
})

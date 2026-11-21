import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { deferred } from '../../test/deferred'
import { issueFixture } from '../issues/issueFixture'
import type { BoardAdapter } from './planningAdapters'
import { useBoardDrag } from './useBoardDrag'

afterEach(cleanup)

const initial = [issueFixture, { ...issueFixture, id: 'second', key: 'TEAM-23' }]

function setup() {
  const changeStatus = vi.fn<BoardAdapter['changeStatus']>().mockResolvedValue(undefined)
  const reorder = vi.fn<NonNullable<BoardAdapter['reorder']>>().mockResolvedValue(undefined)
  const reconcile = vi.fn<() => Promise<void>>().mockResolvedValue(undefined)
  const hook = renderHook(({ issues }) => useBoardDrag(issues, { changeStatus, reorder }, reconcile), {
    initialProps: { issues: initial },
  })
  return { ...hook, changeStatus, reorder, reconcile }
}

it('previews a status change, submits once, and displays the server result', async () => {
  const { result, rerender, changeStatus, reorder, reconcile } = setup()
  const save = deferred<void>()
  changeStatus.mockReturnValue(save.promise)
  const destination = { status: 'done' } as const
  let operation: Promise<void>
  act(() => {
    result.current.start()
    operation = result.current.drop(issueFixture.id, destination)
    result.current.start()
    void result.current.drop(issueFixture.id, destination)
  })
  expect(result.current.issues[0].status).toBe('done')
  expect(result.current.saving).toBe(true)
  expect(changeStatus).toHaveBeenCalledExactlyOnceWith(issueFixture.id, 'done')
  expect(reorder).not.toHaveBeenCalled()

  const saved = [{ ...issueFixture, status: 'done' as const, rank: 'server-rank' }, initial[1]]
  reconcile.mockImplementation(async () => rerender({ issues: saved }))
  await act(async () => {
    save.resolve()
    await operation
  })
  expect(result.current.issues).toEqual(saved)
  expect(result.current.saving).toBe(false)
})

it('persists a same-column reorder through the optional rank adapter', async () => {
  const { result, rerender, changeStatus, reorder, reconcile } = setup()
  const reordered = [initial[1], initial[0]]
  reconcile.mockImplementation(async () => rerender({ issues: reordered }))

  await act(async () => {
    result.current.start()
    await result.current.drop('second', { status: 'todo', beforeIssueId: issueFixture.id })
  })
  expect(reorder).toHaveBeenCalledExactlyOnceWith('second', { beforeIssueId: issueFixture.id })
  expect(changeStatus).not.toHaveBeenCalled()
  expect(result.current.issues).toEqual(reordered)
})

it('ignores unchanged positions, canceled drops, unknown anchors, and stale snapshots', async () => {
  const { result, rerender, changeStatus, reorder, reconcile } = setup()
  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'todo', beforeIssueId: 'second' })
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'todo', beforeIssueId: 'missing' })
    result.current.start()
    result.current.cancel()
    await result.current.drop(issueFixture.id, { status: 'done' })
    result.current.start()
  })
  rerender({ issues: [initial[1], initial[0]] })
  await act(async () => result.current.drop(issueFixture.id, { status: 'done' }))
  expect(changeStatus).not.toHaveBeenCalled()
  expect(reorder).not.toHaveBeenCalled()
  expect(reconcile).not.toHaveBeenCalled()
})

it.each(['status', 'rank', 'network'] as const)('restores the snapshot after a %s failure before reconciliation', async (failure) => {
  const { result, rerender, changeStatus, reorder, reconcile } = setup()
  const fetch = deferred<void>()
  reconcile.mockReturnValue(fetch.promise)
  const error = failure === 'network' ? new TypeError('Failed to fetch') : new Error('Mutation rejected')
  if (failure === 'rank') reorder.mockRejectedValue(error)
  else changeStatus.mockRejectedValue(error)

  const destination = failure === 'rank' ? { status: 'todo' as const } : { status: 'done' as const }
  let operation: Promise<void>
  act(() => {
    result.current.start()
    operation = result.current.drop(issueFixture.id, destination)
  })
  expect(result.current.issues).not.toEqual(initial)
  await waitFor(() => expect(result.current.error).toBe('The issue move could not be saved.'))
  expect(result.current.issues).toEqual(initial)

  // A network failure can happen after the server committed the update.
  const authoritative = failure === 'network' ?
    [{ ...issueFixture, status: 'done' as const }, initial[1]] : initial
  rerender({ issues: authoritative })
  await act(async () => {
    fetch.resolve()
    await operation
  })
  expect(result.current.issues).toEqual(authoritative)
  expect(result.current.error).toBeTruthy()
  expect(reconcile).toHaveBeenCalledOnce()
})

it('blocks subsequent mutations after a failed reconciliation and recovers after a retry', async () => {
  const { result, changeStatus, reconcile } = setup()
  reconcile.mockRejectedValueOnce(new Error('Read failed'))
  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'done' })
  })
  expect(result.current.needsRefresh).toBe(true)
  expect(result.current.issues).toEqual(initial)

  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'in_review' })
    await result.current.retry()
  })
  expect(changeStatus).toHaveBeenCalledOnce()
  expect(result.current.needsRefresh).toBe(false)
  expect(reconcile).toHaveBeenCalledTimes(2)
})

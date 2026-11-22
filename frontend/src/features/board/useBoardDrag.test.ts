import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { deferred } from '../../test/deferred'
import { issueFixture } from '../issues/issueFixture'
import type { IssueListItem, IssueStatus, RankNeighbors } from '../../api/issues'
import { useBoardDrag } from './useBoardDrag'

afterEach(cleanup)

const initial = [issueFixture, { ...issueFixture, id: 'second', key: 'TEAM-23' }]

function setup() {
  const move = vi.fn<(issue: IssueListItem, status: IssueStatus, neighbors: RankNeighbors) => Promise<void>>().mockResolvedValue(undefined)
  const reconcile = vi.fn<() => Promise<void>>().mockResolvedValue(undefined)
  const hook = renderHook(({ issues }) => useBoardDrag(issues, issues, move, reconcile), {
    initialProps: { issues: initial },
  })
  return { ...hook, move, reconcile }
}

it('previews a status change, submits once, and displays the server result', async () => {
  const { result, rerender, move, reconcile } = setup()
  const save = deferred<void>()
  move.mockReturnValue(save.promise)
  const destination = { status: 'done' } as const
  let operation: Promise<void>
  act(() => {
    result.current.start()
    operation = result.current.drop(issueFixture.id, destination, initial)
    result.current.start()
    void result.current.drop(issueFixture.id, destination, initial)
  })
  expect(result.current.issues.find((issue) => issue.id === issueFixture.id)?.status).toBe('done')
  expect(result.current.saving).toBe(true)
  expect(move).toHaveBeenCalledExactlyOnceWith(issueFixture, 'done', { after_id: 'second', before_id: null })

  const saved = [{ ...issueFixture, status: 'done' as const, rank: 'server-rank' }, initial[1]]
  rerender({ issues: [...initial] })
  expect(result.current.issues.find((issue) => issue.id === issueFixture.id)?.status).toBe('done')
  reconcile.mockImplementation(async () => rerender({ issues: saved }))
  await act(async () => {
    save.resolve()
    await operation
  })
  expect(result.current.issues).toEqual(saved)
  expect(result.current.saving).toBe(false)
})

it('persists a same-column reorder through the rank API operation', async () => {
  const { result, rerender, move, reconcile } = setup()
  const reordered = [initial[1], initial[0]]
  reconcile.mockImplementation(async () => rerender({ issues: reordered }))

  await act(async () => {
    result.current.start()
    await result.current.drop('second', { status: 'todo', anchorId: issueFixture.id }, initial)
  })
  expect(move).toHaveBeenCalledExactlyOnceWith(initial[1], 'todo', { after_id: null, before_id: issueFixture.id })
  expect(result.current.issues).toEqual(reordered)
})

it('ignores unchanged positions, canceled drops, unknown anchors, and stale snapshots', async () => {
  const { result, rerender, move, reconcile } = setup()
  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'todo', anchorId: issueFixture.id }, initial)
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'todo', anchorId: 'second' }, initial)
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'todo', anchorId: 'missing' }, initial)
    result.current.start()
    result.current.cancel()
    await result.current.drop(issueFixture.id, { status: 'done' }, initial)
    result.current.start()
  })
  rerender({ issues: [initial[1], initial[0]] })
  await act(async () => result.current.drop(issueFixture.id, { status: 'done' }, initial))
  expect(move).not.toHaveBeenCalled()
  expect(reconcile).not.toHaveBeenCalled()
})

it.each(['status', 'rank', 'network', 'timeout'] as const)('restores the snapshot after a %s failure before reconciliation', async (failure) => {
  const { result, rerender, move, reconcile } = setup()
  const fetch = deferred<void>()
  reconcile.mockReturnValue(fetch.promise)
  const error = failure === 'timeout' ? new DOMException('Request timed out', 'TimeoutError')
    : failure === 'network' ? new TypeError('Failed to fetch') : new Error('Mutation rejected')
  move.mockRejectedValue(error)

  const destination = failure === 'rank' ? { status: 'todo' as const } : { status: 'done' as const }
  let operation: Promise<void>
  act(() => {
    result.current.start()
    operation = result.current.drop(issueFixture.id, destination, initial)
  })
  expect(result.current.issues).not.toEqual(initial)
  await waitFor(() => expect(result.current.error).toContain('The issue move could not be saved.'))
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
  const { result, move, reconcile } = setup()
  reconcile.mockRejectedValueOnce(new Error('Read failed'))
  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'done' }, initial)
  })
  expect(result.current.needsRefresh).toBe(true)
  expect(result.current.issues).toEqual(initial)

  await act(async () => {
    result.current.start()
    await result.current.drop(issueFixture.id, { status: 'in_review' }, initial)
    await result.current.retry()
  })
  expect(move).toHaveBeenCalledOnce()
  expect(result.current.needsRefresh).toBe(false)
  expect(reconcile).toHaveBeenCalledTimes(2)
})

import { useRef, useState } from 'react'
import type { IssueListItem } from '../../api/issues'
import type { BoardAdapter, IssueStatus } from './planningAdapters'

export interface BoardDestination {
  status: IssueStatus
  beforeIssueId?: string
}

function planMove(issues: IssueListItem[], issueId: string, destination: BoardDestination, adapter: BoardAdapter) {
  const issue = issues.find(({ id }) => id === issueId)
  if (!issue || destination.beforeIssueId === issueId) return

  if (issue.status !== destination.status) {
    return {
      issues: issues.map((item) => item === issue ? { ...item, status: destination.status } : item),
      move: () => adapter.changeStatus(issueId, destination.status),
    }
  }
  const { reorder } = adapter
  if (!reorder) return

  const beforeIssueId = destination.beforeIssueId ?? null
  const column = issues.filter(({ status }) => status === issue.status)
  const currentIndex = column.indexOf(issue)
  const nextIssue = column[currentIndex + 1]
  if ((nextIssue?.id ?? null) === beforeIssueId) return

  const reordered = issues.filter((item) => item !== issue)
  const insertIndex = beforeIssueId === null ? reordered.length :
    reordered.findIndex(({ id, status }) => id === beforeIssueId && status === issue.status)
  if (insertIndex < 0) return

  reordered.splice(insertIndex, 0, issue)
  return {
    issues: reordered,
    move: () => reorder(issueId, { beforeIssueId }),
  }
}

export function useBoardDrag(
  issues: IssueListItem[],
  adapter: BoardAdapter,
  reconcile: () => Promise<void>,
) {
  const pending = useRef(false)
  const snapshot = useRef<IssueListItem[] | null>(null)
  const [preview, setPreview] = useState<IssueListItem[] | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [needsRefresh, setNeedsRefresh] = useState(false)

  function start() {
    if (!pending.current && !needsRefresh) snapshot.current = issues
  }

  function cancel() {
    snapshot.current = null
  }

  async function refresh() {
    await reconcile()
    setPreview(null)
    setNeedsRefresh(false)
  }

  async function retry() {
    if (pending.current) return
    pending.current = true
    setSaving(true)
    try {
      await refresh()
    } catch {
      setNeedsRefresh(true)
    } finally {
      pending.current = false
      setSaving(false)
    }
  }

  async function drop(issueId: string, destination?: BoardDestination) {
    const previous = snapshot.current
    cancel()
    if (pending.current || needsRefresh || !previous || !destination) return
    // A background refresh may have changed the board since pickup.
    if (previous !== issues) return
    const plan = planMove(previous, issueId, destination, adapter)
    if (!plan) return

    pending.current = true
    setSaving(true)
    setError(null)
    setPreview(plan.issues)
    try {
      await plan.move()
    } catch {
      setPreview(previous)
      setError('The issue move could not be saved.')
    }

    try {
      await refresh()
    } catch {
      setPreview(previous)
      setNeedsRefresh(true)
    } finally {
      pending.current = false
      setSaving(false)
    }
  }

  return { issues: preview ?? issues, saving, error, needsRefresh, start, cancel, drop, retry }
}

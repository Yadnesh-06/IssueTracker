import { useRef, useState } from 'react'
import type { IssueListItem, IssueStatus, RankNeighbors } from '../../api/issues'
import { planBoardMove, type BoardDestination } from './planBoardMove'
export function useBoardDrag(
  issues: IssueListItem[],
  projectIssues: IssueListItem[],
  move: (issue: IssueListItem, status: IssueStatus, neighbors: RankNeighbors) => Promise<void>,
  reconcile: () => Promise<void>,
) {
  const pending = useRef(false)
  const snapshot = useRef<{ issues: IssueListItem[]; projectIssues: IssueListItem[] } | null>(null)
  const [preview, setPreview] = useState<IssueListItem[] | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [needsRefresh, setNeedsRefresh] = useState(false)

  function start() {
    if (!pending.current && !needsRefresh) snapshot.current = { issues, projectIssues }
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

  async function drop(issueId: string, destination: BoardDestination, laneIssues: IssueListItem[]) {
    const previous = snapshot.current
    cancel()
    if (pending.current || needsRefresh || !previous) return
    // A background refresh may have changed the board since pickup.
    if (previous.issues !== issues || previous.projectIssues !== projectIssues) return
    const plan = planBoardMove(issues, projectIssues, issueId, destination, laneIssues)
    if (!plan) return

    pending.current = true
    setSaving(true)
    setError(null)
    setPreview(plan.preview)
    try {
      await move(plan.issue, destination.status, plan.neighbors)
    } catch (error) {
      setPreview(previous.issues)
      setError(error instanceof Error ? 'The issue move could not be saved. ' + error.message : 'The issue move could not be saved.')
    }

    try {
      await refresh()
    } catch {
      setPreview(previous.issues)
      setNeedsRefresh(true)
    } finally {
      pending.current = false
      setSaving(false)
    }
  }

  return { issues: preview ?? issues, saving, error, needsRefresh, start, cancel, drop, retry }
}

import { listIssues, updateIssue, type IssueListItem } from '../../api/issues'

export type IssueStatus = IssueListItem['status']

export interface BoardAdapter {
  changeStatus(issueId: string, status: IssueStatus): Promise<void>
  reorder?(issueId: string, position: { beforeIssueId: string | null }): Promise<void>
}

// UI operations for a future sprint adapter. Transport details belong in that adapter.
export interface SprintLifecycleAdapter {
  start(sprintId: string): Promise<void>
  complete(sprintId: string): Promise<void>
}

export const projectBoardAdapter: BoardAdapter = {
  async changeStatus(issueId, status) {
    const updated = await updateIssue(issueId, { status })
    if (updated?.id !== issueId || updated.status !== status) {
      throw new Error('Unexpected issue status response')
    }
  },
}

export async function listProjectBoardIssues(project: string, signal?: AbortSignal) {
  const limit = 100
  const issues = new Map<string, IssueListItem>()
  for (let offset = 0; ; offset += limit) {
    const page = await listIssues({ project, limit, offset, order: 'rank' }, signal)
    for (const issue of page.items) issues.set(issue.id, issue)
    if (!page.items.length || offset + page.items.length >= page.total) {
      return Array.from(issues.values())
    }
  }
}

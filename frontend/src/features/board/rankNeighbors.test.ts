import { describe, expect, it } from 'vitest'

import type { IssueListItem } from '../../api/issues'
import { getRankNeighbors } from './rankNeighbors'

function issue(id: string, rank: string): IssueListItem {
  return {
    id,
    key: `TEAM-${id}`,
    type: 'task',
    title: id,
    status: 'todo',
    priority: 'none',
    assignee_id: null,
    reporter_id: 'reporter',
    parent_id: null,
    parent_key: null,
    sprint_id: null,
    labels: [],
    story_points: null,
    due_date: null,
    rank,
    updated_at: '2026-11-20T00:00:00Z',
  }
}

describe('getRankNeighbors', () => {
  it('returns the adjacent project neighbors before a target', () => {
    const issues = [issue('a', 'A'), issue('b', 'B'), issue('c', 'C')]

    expect(getRankNeighbors(issues, 'c', 'b', 'before')).toEqual({
      after_id: 'a',
      before_id: 'b',
    })
  })

  it('uses an open bound at the start or end of the project order', () => {
    const issues = [issue('a', 'A'), issue('b', 'B')]

    expect(getRankNeighbors(issues, 'b', 'a', 'before')).toEqual({
      after_id: null,
      before_id: 'a',
    })
    expect(getRankNeighbors(issues, 'a', 'b', 'after')).toEqual({
      after_id: 'b',
      before_id: null,
    })
  })

  it('sorts base62 ranks using the agreed alphabet order', () => {
    const issues = [issue('lower', 'fK'), issue('upper', 'Kf'), issue('middle', 'U')]

    expect(getRankNeighbors(issues, 'lower', 'middle', 'before')).toEqual({
      after_id: 'upper',
      before_id: 'middle',
    })
  })

  it('returns null when the target is not in the project issue list', () => {
    expect(getRankNeighbors([issue('a', 'A')], 'a', 'missing', 'before')).toBeNull()
  })
})

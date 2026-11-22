import type { IssueDetail } from '../../api/issues'

export const issueFixture: IssueDetail = {
  id: 'issue-id', key: 'TEAM-21', project_id: 'project-id', title: 'Fix login',
  type: 'bug', description: 'The login page fails.', status: 'todo', priority: 'medium',
  assignee_id: null, reporter_id: 'reporter-id', labels: ['auth'], story_points: '3.0',
  start_date: '2026-11-21', due_date: '2026-11-23', rank: 'rank',
  parent_id: null, parent_key: null,
  created_at: '2026-11-20T00:00:00Z', updated_at: '2026-11-20T00:00:00Z',
  subtasks: [{ id: 'child-id', key: 'TEAM-22', title: 'Check logs', status: 'done', assignee_id: null, type: 'task' }],
}

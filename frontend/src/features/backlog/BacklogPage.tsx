import { useQueries, useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'

import { getProjectIssues } from '../../api/issues'
import { getProjectSprints } from '../../api/sprints'
import { IssueCard } from '../board/IssueCard'
import { ProjectWorkspace } from '../projects/ProjectWorkspace'
import { useAssigneeNames } from '../projects/useAssigneeNames'
import { useProject } from '../projects/useProject'
import { getRankNeighbors } from '../board/rankNeighbors'
import { useRankIssue } from '../board/useRankIssue'

function formatSprintDates(start: string | null, end: string | null) {
  if (!start && !end) return 'Dates not set'
  const format = (value: string) =>
    new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(
      new Date(`${value}T00:00:00`),
    )
  if (start && end) return `${format(start)} – ${format(end)}`
  return start ? `Starts ${format(start)}` : `Ends ${format(end!)}`
}

function ProjectLoadingState({ message, isError = false }: { message: string; isError?: boolean }) {
  return (
    <main className="workspace-page">
      <div className={isError ? 'workspace-state workspace-state-error' : 'workspace-state'} role={isError ? 'alert' : 'status'}>
        {message}
      </div>
    </main>
  )
}

export function BacklogPage() {
  const { projectId } = useParams()
  const projectQuery = useProject(projectId)
  const project = projectQuery.project
  const sprintsQuery = useQuery({
    queryKey: ['sprints', projectId],
    queryFn: () => getProjectSprints(projectId!),
    enabled: Boolean(project),
  })
  const backlogQuery = useQuery({
    queryKey: ['issues', { project: projectId, sprint: 'none' }],
    queryFn: () => getProjectIssues({ projectId: projectId!, sprint: 'none' }),
    enabled: Boolean(project),
  })
  const sprints = sprintsQuery.data?.items ?? []
  const sprintIssueQueries = useQueries({
    queries: sprints.map((sprint) => ({
      queryKey: ['issues', { project: projectId, sprint: sprint.id }],
      queryFn: () => getProjectIssues({ projectId: projectId!, sprint: sprint.id }),
      enabled: Boolean(project),
    })),
  })
  const allIssues = [
    ...(backlogQuery.data ?? []),
    ...sprintIssueQueries.flatMap((query) => query.data ?? []),
  ]
  const assignees = useAssigneeNames(
    allIssues.flatMap((issue) => (issue.assignee_id ? [issue.assignee_id] : [])),
  )
  const rankMutation = useRankIssue(projectId)
  const rankIndexReady =
    backlogQuery.isSuccess &&
    sprintsQuery.isSuccess &&
    sprintIssueQueries.every((query) => query.isSuccess)

  function moveIssue(
    issueId: string,
    targetId: string,
    placement: 'before' | 'after',
  ) {
    const neighbors = getRankNeighbors(allIssues, issueId, targetId, placement)
    if (neighbors) rankMutation.mutate({ issueId, ...neighbors })
  }

  if (projectQuery.isPending) return <ProjectLoadingState message="Loading project…" />
  if (projectQuery.isError) return <ProjectLoadingState message="We couldn’t load this project." isError />
  if (!project) return <ProjectLoadingState message="This project could not be found." isError />

  return (
    <ProjectWorkspace project={project} view="backlog">
      <section className="backlog-intro">
        <div>
          <p className="workspace-eyebrow">PLAN THE WORK</p>
          <h2>Backlog</h2>
          <p className="workspace-muted">Unscheduled issues and work organized into sprints.</p>
        </div>
        <div className="backlog-summary">
          <span><strong>{backlogQuery.data?.length ?? '—'}</strong> in backlog</span>
          <span><strong>{sprints.length}</strong> sprints</span>
        </div>
      </section>

      {(backlogQuery.isError || sprintsQuery.isError) && (
        <div className="workspace-inline-error" role="alert">
          Some project work could not be loaded. Refresh to try again.
        </div>
      )}
      {rankMutation.isError && (
        <div className="workspace-inline-error" role="alert">The issue order couldn’t be updated. It has been refreshed to the saved order.</div>
      )}

      <section className="backlog-section" aria-labelledby="backlog-issues-title">
        <div className="section-heading-row">
          <div className="section-heading-icon backlog-icon" aria-hidden="true">↓</div>
          <div>
            <h2 id="backlog-issues-title">Backlog</h2>
            <p>Issues waiting to be planned</p>
          </div>
          <span className="section-count">{backlogQuery.data?.length ?? 0}</span>
        </div>
        {backlogQuery.isPending ? (
          <div className="workspace-subtle-state" role="status">Loading backlog…</div>
        ) : backlogQuery.isError ? null : backlogQuery.data?.length ? (
          <div className="backlog-issue-list">
            {backlogQuery.data.map((issue, index) => (
              <IssueCard
                key={issue.id}
                issue={issue}
                projectId={projectId!}
                assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                compact
                onMoveUp={index > 0 ? () => moveIssue(issue.id, backlogQuery.data[index - 1].id, 'before') : undefined}
                onMoveDown={index < backlogQuery.data.length - 1 ? () => moveIssue(issue.id, backlogQuery.data[index + 1].id, 'after') : undefined}
                moveUpDisabled={!rankIndexReady}
                moveDownDisabled={!rankIndexReady}
                isMoving={rankMutation.isPending}
              />
            ))}
          </div>
        ) : (
          <div className="workspace-subtle-state">Your backlog is clear. New unscheduled issues will show up here.</div>
        )}
      </section>

      <section className="sprint-section" aria-labelledby="sprints-title">
        <div className="section-heading-row sprint-list-heading">
          <div className="section-heading-icon sprint-icon" aria-hidden="true">◷</div>
          <div>
            <h2 id="sprints-title">Sprints</h2>
            <p>Planned, active, and completed iterations</p>
          </div>
          <span className="section-count">{sprints.length}</span>
        </div>
        {sprintsQuery.isPending ? (
          <div className="workspace-subtle-state" role="status">Loading sprints…</div>
        ) : sprintsQuery.isError ? null : sprints.length === 0 ? (
          <div className="workspace-subtle-state">No sprints for this project yet.</div>
        ) : (
          <div className="sprint-list">
            {sprints.map((sprint, index) => {
              const issues = sprintIssueQueries[index]?.data ?? []
              const query = sprintIssueQueries[index]
              return (
                <details className="sprint-panel" key={sprint.id} open={sprint.state === 'active'}>
                  <summary>
                    <span className="sprint-chevron" aria-hidden="true">⌄</span>
                    <span className={`sprint-state-dot sprint-state-${sprint.state}`} aria-hidden="true" />
                    <span className="sprint-summary-main">
                      <strong>{sprint.name}</strong>
                      <span>{formatSprintDates(sprint.start_date, sprint.end_date)}</span>
                    </span>
                    <span className={`sprint-state-label sprint-state-label-${sprint.state}`}>{sprint.state}</span>
                    <span className="section-count">{query?.isPending ? '…' : issues.length}</span>
                  </summary>
                  <div className="sprint-panel-content">
                    {query?.isError ? (
                      <div className="workspace-inline-error" role="alert">Couldn’t load issues for this sprint.</div>
                    ) : query?.isPending ? (
                      <div className="workspace-subtle-state" role="status">Loading sprint issues…</div>
                    ) : issues.length ? (
                      <div className="backlog-issue-list">
                        {issues.map((issue, issueIndex) => (
                          <IssueCard
                            key={issue.id}
                            issue={issue}
                            projectId={projectId!}
                            assigneeName={assignees.nameOf(issue.assignee_id) ?? undefined}
                            compact
                            onMoveUp={issueIndex > 0 ? () => moveIssue(issue.id, issues[issueIndex - 1].id, 'before') : undefined}
                            onMoveDown={issueIndex < issues.length - 1 ? () => moveIssue(issue.id, issues[issueIndex + 1].id, 'after') : undefined}
                            moveUpDisabled={!rankIndexReady}
                            moveDownDisabled={!rankIndexReady}
                            isMoving={rankMutation.isPending}
                          />
                        ))}
                      </div>
                    ) : (
                      <div className="workspace-subtle-state">No issues are assigned to this sprint.</div>
                    )}
                  </div>
                </details>
              )
            })}
          </div>
        )}
      </section>
    </ProjectWorkspace>
  )
}

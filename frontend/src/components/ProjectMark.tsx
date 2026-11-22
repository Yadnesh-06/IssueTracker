const colors = ['blue', 'teal', 'violet', 'amber'] as const

export function ProjectMark({ projectKey }: { projectKey: string }) {
  const color = colors[[...projectKey].reduce((sum, letter) => sum + letter.charCodeAt(0), 0) % colors.length]
  return <span className="work-project-mark" data-color={color} aria-hidden="true">{projectKey.slice(0, 3)}</span>
}

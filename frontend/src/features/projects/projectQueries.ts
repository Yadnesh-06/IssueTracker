import { queryOptions } from '@tanstack/react-query'
import { listProjects } from '../../api/projects'

export const projectPageSize = 20

export function projectPageQuery(offset: number) {
  return queryOptions({
    queryKey: ['projects', offset],
    queryFn: ({ signal }) => listProjects(projectPageSize + 1, offset, signal),
  })
}

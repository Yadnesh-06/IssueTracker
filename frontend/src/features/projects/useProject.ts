import { useQuery } from '@tanstack/react-query'

import { getProjects } from '../../api/projects'

export function useProject(projectId: string | undefined) {
  const projectsQuery = useQuery({
    queryKey: ['projects'],
    queryFn: getProjects,
  })

  return {
    ...projectsQuery,
    project: projectsQuery.data?.find((project) => project.id === projectId),
  }
}

import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { noticeSessionEnd } from '../features/auth/session'

/** The app's query client: every failed request is checked for a session that ended mid-use. */
export function createQueryClient(retry: number | false = 1): QueryClient {
  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        noticeSessionEnd(error, queryClient)
      },
    }),
    mutationCache: new MutationCache({
      onError: (error) => {
        noticeSessionEnd(error, queryClient)
      },
    }),
    defaultOptions: {
      queries: { retry, refetchOnWindowFocus: false },
    },
  })
  return queryClient
}

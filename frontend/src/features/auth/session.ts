import { type QueryClient, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { getMeQueryKey, useLogout, useMe } from '../../api/generated/api'
import type { Role, UserRead } from '../../api/generated/model'
import { ApiError } from '../../api/http'

const HOME_BY_ROLE: Record<Role, string> = {
  customer: '/app',
  courier: '/courier',
  admin: '/admin',
}

/** Only same-site paths, so a crafted link can't send the user to another site after login.
 * Browsers read a backslash as a slash, so a path starting with "/\" also leaves the site. */
export function safeNext(next: string | null): string | null {
  if (!next?.startsWith('/') || next.startsWith('//') || next.includes('\\')) return null
  return next
}

export function homePathFor(role: Role): string {
  return HOME_BY_ROLE[role]
}

/** Whether the API answered "not logged in", as opposed to failing to answer. */
function isLoggedOut(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401
}

/** The session check: the user (`null` when logged out, `undefined` while checking) and, when the
 * API couldn't be asked at all, the error and a way to ask again. */
export function useSession(): {
  user: UserRead | null | undefined
  error: unknown
  retry: () => void
} {
  const { data, isPending, error, refetch } = useMe({
    // A 401 just means "logged out": don't retry it.
    query: { retry: (count, failure) => !isLoggedOut(failure) && count < 1, staleTime: 5 * 60_000 },
  })
  const retry = useCallback(() => {
    void refetch()
  }, [refetch])
  if (isPending) return { user: undefined, error: null, retry }
  if (error)
    return isLoggedOut(error)
      ? { user: null, error: null, retry }
      : { user: undefined, error, retry }
  return { user: data, error: null, retry }
}

/** The logged-in user, `null` when logged out (or when the API can't say), `undefined` while it's being checked. */
export function useCurrentUser(): UserRead | null | undefined {
  const { user, error } = useSession()
  return error ? null : user
}

const SESSION_ENDED = 'parcelflow:session-ended'

/** Called for every failed request: when the API says the session is over while someone was
 * logged in, check it again (which sends them to the login page) and leave a note for that page. */
export function noticeSessionEnd(error: unknown, queryClient: QueryClient) {
  if (!(error instanceof ApiError) || error.message !== 'not_authenticated') return
  if (!queryClient.getQueryData(getMeQueryKey())) return
  try {
    sessionStorage.setItem(SESSION_ENDED, '1')
  } catch {
    // Storage off: the login page just shows no note.
  }
  // Reset, not just refetch: the old user goes, so the next 401 (from that check) doesn't come back here.
  void queryClient.resetQueries({ queryKey: getMeQueryKey() })
}

/** True once after the session ended mid-use, so the login page can say why it's showing. */
export function takeSessionEnded(): boolean {
  try {
    const ended = sessionStorage.getItem(SESSION_ENDED) === '1'
    sessionStorage.removeItem(SESSION_ENDED)
    return ended
  } catch {
    return false
  }
}

/** What to do once the API has started a session: remember the user, use their language and
 * open their panel (or the page they were trying to reach). */
export function useOnLoggedIn() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { i18n } = useTranslation()

  return useCallback(
    (user: UserRead, next?: string | null) => {
      queryClient.setQueryData(getMeQueryKey(), user)
      void i18n.changeLanguage(user.language)
      void navigate(next ?? homePathFor(user.role), { replace: true })
    },
    [queryClient, navigate, i18n],
  )
}

export function useLogOut() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { mutate, isPending } = useLogout({
    mutation: {
      onSettled: () => {
        // Drop every cached answer: they belonged to the previous user.
        queryClient.clear()
        void navigate('/', { replace: true })
      },
    },
  })
  return {
    logOut: () => {
      mutate()
    },
    isPending,
  }
}

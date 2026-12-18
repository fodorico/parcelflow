import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mockFetch, notAuthenticated, renderApp, user } from '../../test/api'

const health = { 'GET /api/health': Response.json({ status: 'ok' }) }

afterEach(() => {
  vi.unstubAllGlobals()
  sessionStorage.clear()
})

describe('session errors', () => {
  it('says the server is down instead of asking a logged-in user to log in', async () => {
    let up = false
    mockFetch({
      ...health,
      'GET /api/auth/me': () =>
        up ? Response.json(user()) : Response.json({ detail: 'oops' }, { status: 503 }),
      'GET /api/shipments': Response.json([]),
    })
    const router = renderApp('/app')

    expect(
      await screen.findByRole(
        'heading',
        { name: "Can't reach ParcelFlow right now" },
        { timeout: 4000 },
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'The server had a problem and could not finish this. Try again in a few minutes.',
    )
    expect(router.state.location.pathname).toBe('/app')

    up = true
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('button', { name: 'New shipment' })).toBeInTheDocument()
  })

  it('sends someone whose session ended to the login page and says why', async () => {
    let loggedIn = true
    mockFetch({
      ...health,
      'GET /api/auth/me': () => (loggedIn ? Response.json(user()) : notAuthenticated()),
      'GET /api/auth/demo-accounts': Response.json([]),
      'GET /api/shipments': () => {
        loggedIn = false
        return notAuthenticated()
      },
    })
    const router = renderApp('/app')

    expect(
      await screen.findByText('Your session ended. Log in again to continue.'),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
  })

  it('a first visit to the login page has no note', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': notAuthenticated(),
      'GET /api/auth/demo-accounts': Response.json([]),
    })
    renderApp('/login')

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(
      screen.queryByText('Your session ended. Log in again to continue.'),
    ).not.toBeInTheDocument()
  })
})

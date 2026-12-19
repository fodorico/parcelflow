import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockFetch, notAuthenticated, renderApp } from '../test/api'

const health = { 'GET /api/health': Response.json({ status: 'ok' }) }

describe('public tracking', () => {
  it('shows where a shipment stands from its code, with no account', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': notAuthenticated,
      'GET /api/track/PF-ABCD2345': Response.json({
        tracking_code: 'PF-ABCD2345',
        status: 'out_for_delivery',
        district: 'Almagro',
        city: 'Ciudad de Buenos Aires',
        window_start: '09:00:00',
        window_end: '13:00:00',
        packages: 2,
        stops_before: 2,
        history: [
          { status: 'created', at: '2026-12-18T12:00:00Z', reason: null },
          { status: 'out_for_delivery', at: '2026-12-18T13:00:00Z', reason: null },
        ],
      }),
    })
    const router = renderApp('/track')

    await userEvent.type(await screen.findByLabelText('Tracking code'), ' pf-abcd2345 ')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))

    expect(router.state.location.pathname).toBe('/track/PF-ABCD2345')
    expect(
      await screen.findByText('The courier has 2 deliveries before this one.'),
    ).toBeInTheDocument()
    expect(screen.getByText(/Almagro/)).toBeInTheDocument()
  })

  it('says when a code does not exist', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': notAuthenticated,
      'GET /api/track/PF-NOPE2345': Response.json(
        { detail: 'tracking_not_found' },
        { status: 404 },
      ),
    })
    renderApp('/track/PF-NOPE2345')

    expect(await screen.findByRole('alert')).toHaveTextContent("There's no shipment with that code")
  })
})

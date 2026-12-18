import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import type { ShipmentEventRead, ShipmentRead, UserRead } from '../api/generated/model'
import { routes } from '../routes'

type Handler = (init: RequestInit | undefined) => Response
/** Answers keyed by "METHOD /path" (the query string is ignored). */
export type Routes = Record<string, Handler | Response>

export const notAuthenticated = () =>
  Response.json({ detail: 'not_authenticated' }, { status: 401 })

/** Replaces fetch with fixed answers; unknown requests fail the test with a clear message. */
export function mockFetch(routes: Routes) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input), 'http://localhost')
    const key = `${init?.method ?? 'GET'} ${url.pathname}`
    const answer = routes[key]
    if (!answer) throw new Error(`Unexpected request: ${key}`)
    return Promise.resolve(typeof answer === 'function' ? answer(init) : answer.clone())
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export function renderApp(path = '/') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

export function user(overrides: Partial<UserRead> = {}): UserRead {
  return {
    id: 1,
    email: 'ana@example.com',
    full_name: 'Ana Ruiz',
    role: 'customer',
    country_code: 'AR',
    language: 'en',
    is_active: true,
    is_demo: false,
    vehicle: null,
    plate: null,
    capacity: null,
    created_at: '2026-11-09T00:00:00Z',
    ...overrides,
  }
}

export function event(overrides: Partial<ShipmentEventRead> = {}): ShipmentEventRead {
  return {
    id: crypto.randomUUID(),
    position: 1,
    status: 'created',
    at: '2026-12-18T12:00:00Z',
    by_role: 'customer',
    courier_id: null,
    reason: null,
    received_by: null,
    latitude: null,
    longitude: null,
    accuracy_m: null,
    has_photo: false,
    has_signature: false,
    ...overrides,
  }
}

export function shipment(overrides: Partial<ShipmentRead> = {}): ShipmentRead {
  const status = overrides.status ?? 'created'
  return {
    id: crypto.randomUUID(),
    tracking_code: 'PF-ABCD2345',
    customer_id: 1,
    country_code: 'AR',
    recipient: 'Lucía Prueba',
    address: 'Av. Corrientes 1234',
    district: 'San Nicolás',
    city: 'Ciudad de Buenos Aires',
    phone: null,
    window_start: '09:00:00',
    window_end: '13:00:00',
    packages: 2,
    notes: null,
    courier_id: null,
    stop: null,
    price_minor: null,
    currency: 'ARS',
    status,
    created_at: '2026-12-18T12:00:00Z',
    history: [event({ status })],
    ...overrides,
  }
}

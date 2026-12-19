import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { event, mockFetch, renderApp, shipment, user } from '../../test/api'

const health = { 'GET /api/health': Response.json({ status: 'ok' }) }

function bodyOf(fetchMock: ReturnType<typeof mockFetch>, key: string): unknown {
  const call = fetchMock.mock.calls.find(([input, init]) => {
    const href = input instanceof Request ? input.url : input instanceof URL ? input.href : input
    return `${init?.method ?? 'GET'} ${new URL(href, 'http://localhost').pathname}` === key
  })
  const body = call?.[1]?.body
  return typeof body === 'string' ? JSON.parse(body) : undefined
}

describe('shipments', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('a customer creates a shipment and sees it listed', async () => {
    const created = shipment({ recipient: 'Pedro Gómez' })
    let list = [shipment()]
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': () => Response.json(list),
      'POST /api/shipments': () => {
        list = [created, ...list]
        return Response.json(created, { status: 201 })
      },
    })
    renderApp('/app')

    expect(await screen.findByRole('heading', { name: 'Lucía Prueba' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'New shipment' }))
    await userEvent.type(screen.getByLabelText('Recipient'), 'Pedro Gómez')
    await userEvent.type(screen.getByLabelText('Address'), 'Av. Santa Fe 900')
    await userEvent.type(screen.getByLabelText('District'), 'Retiro')
    await userEvent.type(screen.getByLabelText('City'), 'Ciudad de Buenos Aires')
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

    expect(await screen.findByRole('heading', { name: 'Pedro Gómez' })).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST /api/shipments')).toMatchObject({
      recipient: 'Pedro Gómez',
      address: 'Av. Santa Fe 900',
      district: 'Retiro',
      packages: 1,
      window_start: '09:00',
      window_end: '18:00',
      phone: null,
      cod_minor: null,
    })
  })

  it('a customer asks the courier to collect on delivery', async () => {
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([]),
      'POST /api/shipments': Response.json(shipment(), { status: 201 }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'New shipment' }))
    await userEvent.type(screen.getByLabelText('Recipient'), 'Pedro Gómez')
    await userEvent.type(screen.getByLabelText('Address'), 'Av. Santa Fe 900')
    await userEvent.type(screen.getByLabelText('District'), 'Retiro')
    await userEvent.type(screen.getByLabelText('City'), 'Ciudad de Buenos Aires')
    await userEvent.type(screen.getByLabelText('Collect on delivery (optional)'), '0')
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))
    expect(
      await screen.findByText('An amount above zero, like 12500 or 12500.50.'),
    ).toBeInTheDocument()

    await userEvent.clear(screen.getByLabelText('Collect on delivery (optional)'))
    await userEvent.type(screen.getByLabelText('Collect on delivery (optional)'), '12500,5')
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))
    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/shipments')).toMatchObject({ cod_minor: 1_250_050 })
    })
  })

  it('a courier says how a cash-on-delivery shipment was paid', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'out_for_delivery', stop: 1, courier_id: 1, cod_minor: 1_250_000 }),
      ]),
      [`POST /api/shipments/${id}/events`]: Response.json(shipment({ id, status: 'delivered' })),
    })
    renderApp('/courier')

    expect(await screen.findByText(/Collect on delivery: ARS/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Delivered' }))
    await userEvent.type(screen.getByLabelText('Received by'), 'Lucía')
    expect(screen.getByRole('button', { name: 'Confirm delivery' })).toBeDisabled()
    await userEvent.selectOptions(screen.getByLabelText('How did they pay?'), 'cash')
    await userEvent.click(screen.getByRole('button', { name: 'Confirm delivery' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/events`)).toMatchObject({
        action: 'deliver',
        payment_method: 'cash',
      })
    })
  })

  it('the form explains what is missing', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([]),
    })
    renderApp('/app')

    expect(await screen.findByText("You haven't sent anything yet.")).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'New shipment' }))
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

    expect(screen.getAllByText('Required.')).toHaveLength(4)
  })

  it('a courier delivers a stop with who received it', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier', full_name: 'Bruno Díaz' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'out_for_delivery', stop: 1, courier_id: 1 }),
      ]),
      [`POST /api/shipments/${id}/events`]: Response.json(shipment({ id, status: 'delivered' })),
    })
    renderApp('/courier')

    expect(
      await screen.findByRole('heading', { name: 'Stop 1 · Lucía Prueba' }),
    ).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Delivered' }))
    await userEvent.type(screen.getByLabelText('Received by'), 'Lucía')
    await userEvent.click(screen.getByRole('button', { name: 'Confirm delivery' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/events`)).toMatchObject({
        action: 'deliver',
        received_by: 'Lucía',
      })
    })
  })

  it('a courier asks for the PIN when the shipment has one', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'out_for_delivery', stop: 1, courier_id: 1, pin_required: true }),
      ]),
      [`POST /api/shipments/${id}/events`]: Response.json(shipment({ id, status: 'delivered' })),
    })
    renderApp('/courier')

    await userEvent.click(await screen.findByRole('button', { name: 'Delivered' }))
    await userEvent.type(screen.getByLabelText('Received by'), 'Lucía')
    const confirm = screen.getByRole('button', { name: 'Confirm delivery' })
    expect(confirm).toBeDisabled()
    await userEvent.type(screen.getByLabelText('PIN from the recipient'), '48a21')
    expect(screen.getByLabelText('PIN from the recipient')).toHaveValue('4821')
    await userEvent.click(confirm)

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/events`)).toMatchObject({
        action: 'deliver',
        received_by: 'Lucía',
        pin: '4821',
      })
    })
  })

  it('a customer sees the PIN to pass on, and rates the delivery', async () => {
    const waiting = shipment({ recipient: 'Pedro Gómez', status: 'assigned', delivery_pin: '0372' })
    const delivered = shipment({ status: 'delivered' })
    let list = [waiting, delivered]
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': () => Response.json(list),
      [`POST /api/shipments/${delivered.id}/rating`]: () => {
        list = [waiting, { ...delivered, rating: 4, rating_comment: 'Muy bien' }]
        return Response.json(list[1])
      },
    })
    renderApp('/app')

    expect(await screen.findByText('0372')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '4 stars' }))
    await userEvent.type(screen.getByLabelText('Comment (optional)'), 'Muy bien')
    await userEvent.click(screen.getByRole('button', { name: 'Save rating' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${delivered.id}/rating`)).toEqual({
        stars: 4,
        comment: 'Muy bien',
      })
    })
    expect(await screen.findByText(/Rated 4 stars out of 5/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Change rating' })).toBeInTheDocument()
  })

  it('a customer asks for another visit after a failed one, to leave it at reception', async () => {
    const failed = shipment({ status: 'failed', window_start: '09:00:00', window_end: '13:00:00' })
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([failed]),
      [`POST /api/shipments/${failed.id}/reschedule`]: Response.json({
        ...failed,
        status: 'assigned',
      }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'Reschedule delivery' }))
    const from = screen.getByLabelText('Deliver from')
    await userEvent.clear(from)
    await userEvent.type(from, '16:00')
    const to = screen.getByLabelText('Deliver until')
    await userEvent.clear(to)
    await userEvent.type(to, '19:00')
    await userEvent.click(screen.getByRole('button', { name: 'Leave it at reception' }))
    await userEvent.click(screen.getByRole('button', { name: 'Ask for another visit' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${failed.id}/reschedule`)).toEqual({
        window_start: '16:00',
        window_end: '19:00',
        notes: 'Leave it at reception',
      })
    })
  })

  it('a customer changes the delivery instructions', async () => {
    const waiting = shipment({ status: 'assigned', notes: null })
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([waiting]),
      [`PUT /api/shipments/${waiting.id}/instructions`]: Response.json({
        ...waiting,
        notes: 'Bell 3B',
      }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'Add instructions' }))
    await userEvent.type(screen.getByLabelText('Delivery instructions'), ' Bell 3B ')
    await userEvent.click(screen.getByRole('button', { name: 'Save instructions' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `PUT /api/shipments/${waiting.id}/instructions`)).toEqual({
        notes: 'Bell 3B',
      })
    })
  })

  it('a courier says why a stop failed', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'out_for_delivery', stop: 1, courier_id: 1 }),
      ]),
      [`POST /api/shipments/${id}/events`]: Response.json(shipment({ id, status: 'failed' })),
    })
    renderApp('/courier')

    await userEvent.click(await screen.findByRole('button', { name: 'Not delivered' }))
    await userEvent.selectOptions(screen.getByLabelText('Reason'), 'place_closed')
    await userEvent.click(screen.getByRole('button', { name: 'Confirm' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/events`)).toMatchObject({
        action: 'fail',
        reason: 'place_closed',
      })
    })
  })

  it('an admin receives a shipment and assigns it to a courier with room', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'admin' })),
      'GET /api/privacy': Response.json({ retention_days: null, erasable_now: 0 }),
      'GET /api/shifts': Response.json([]),
      'GET /api/zones': Response.json([]),
      'GET /api/users': Response.json([
        user({ id: 7, role: 'courier', full_name: 'Bruno Díaz', capacity: 20 }),
        user({ id: 8, role: 'courier', full_name: 'Full Courier', capacity: 1 }),
        user({ id: 9, role: 'courier', full_name: 'Jane Roe', country_code: 'US' }),
      ]),
      'GET /api/shipments': Response.json([
        shipment({ status: 'created', recipient: 'To receive' }),
        shipment({ id, status: 'in_warehouse' }),
      ]),
      [`POST /api/shipments/${id}/assign`]: Response.json(shipment({ id, status: 'assigned' })),
    })
    renderApp('/admin')

    expect(await screen.findByText('0 of 20 packages on board')).toBeInTheDocument()
    expect(screen.queryByText('Jane Roe')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mark as received' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('tab', { name: 'In the warehouse (1)' }))
    const select = screen.getByLabelText('Courier')
    expect(within(select).getByRole('option', { name: 'Full Courier (full)' })).toBeDisabled()
    await userEvent.selectOptions(select, '7')
    await userEvent.click(screen.getByRole('button', { name: 'Assign' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/assign`)).toEqual({ courier_id: 7 })
    })
  })

  it('an admin adds a zone and assigns the warehouse by zone', async () => {
    const zone = {
      id: 1,
      name: 'Centro',
      districts: ['Balvanera', 'Almagro'],
      courier_id: 7,
      courier_name: 'Bruno Díaz',
    }
    let zones: unknown[] = []
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'admin' })),
      'GET /api/privacy': Response.json({ retention_days: null, erasable_now: 0 }),
      'GET /api/shifts': Response.json([]),
      'GET /api/zones': () => Response.json(zones),
      'GET /api/users': Response.json([user({ id: 7, role: 'courier', full_name: 'Bruno Díaz' })]),
      'GET /api/shipments': Response.json([shipment({ status: 'in_warehouse' })]),
      'POST /api/zones': () => {
        zones = [zone]
        return Response.json(zone, { status: 201 })
      },
      'POST /api/zones/assign': Response.json({
        assigned: [shipment({ status: 'assigned', courier_id: 7, stop: 1 })],
        unmatched: 2,
        full: 0,
      }),
    })
    renderApp('/admin')

    expect(await screen.findByText('No zones yet.')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Zone name'), 'Centro')
    await userEvent.type(
      screen.getByLabelText('Districts, separated by commas'),
      'Balvanera, Almagro,',
    )
    await userEvent.selectOptions(screen.getByLabelText('Zone courier'), '7')
    await userEvent.click(screen.getByRole('button', { name: 'Add zone' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/zones')).toEqual({
        name: 'Centro',
        districts: ['Balvanera', 'Almagro'],
        courier_id: 7,
      })
    })
    expect(await screen.findByText('Balvanera, Almagro')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Assign by zone' }))
    expect(
      await screen.findByText(
        '1 shipment assigned. 2 stayed in the warehouse: their district is in no zone with a courier.',
      ),
    ).toBeInTheDocument()
  })

  it('a courier starts and ends their shift with the odometer', async () => {
    const shift = {
      id: 'f0000000-0000-4000-8000-000000000001',
      courier_id: 1,
      courier_name: 'Bruno Díaz',
      started_at: '2026-12-19T11:00:00Z',
      ended_at: null,
      start_km: 1000,
      end_km: null,
      minutes: 380,
      km: null,
      delivered: 12,
      failed: 1,
      currency: 'ARS',
      cost_minor: null,
      cost_per_delivery_minor: null,
    }
    let shifts: unknown[] = []
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': () => Response.json(shifts),
      'GET /api/shipments': Response.json([]),
      'POST /api/shifts': () => {
        shifts = [shift]
        return Response.json(shift, { status: 201 })
      },
      [`POST /api/shifts/${shift.id}/end`]: () => {
        const ended = {
          ...shift,
          ended_at: '2026-12-19T17:20:00Z',
          end_km: 1042,
          km: 42,
          cost_minor: 630000,
          cost_per_delivery_minor: 52500,
        }
        shifts = [ended]
        return Response.json(ended)
      },
    })
    renderApp('/courier')

    await userEvent.type(await screen.findByLabelText('Odometer kilometers (optional)'), '1000')
    await userEvent.click(screen.getByRole('button', { name: 'Start shift' }))
    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/shifts')).toMatchObject({ odometer_km: 1000 })
    })
    expect(await screen.findByText('Ongoing: 6 h 20 min · 12 deliveries')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Odometer kilometers (optional)'), '1042')
    await userEvent.click(screen.getByRole('button', { name: 'End shift' }))
    expect(
      await screen.findByText(/Ended: 6 h 20 min · 42 km · 12 deliveries · .*525.* per delivery/),
    ).toBeInTheDocument()
  })

  it('an admin keeps personal data 30 days and erases what is past it', async () => {
    let privacy = { retention_days: null as number | null, erasable_now: 0 }
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'admin' })),
      'GET /api/zones': Response.json([]),
      'GET /api/shifts': Response.json([]),
      'GET /api/privacy': () => Response.json(privacy),
      'GET /api/users': Response.json([]),
      'GET /api/shipments': Response.json([]),
      'PUT /api/privacy': () => {
        privacy = { retention_days: 30, erasable_now: 4 }
        return Response.json(privacy)
      },
      'POST /api/privacy/erase': Response.json({ erased: 4 }),
    })
    renderApp('/admin')

    await userEvent.type(await screen.findByLabelText('Days kept'), '30')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'PUT /api/privacy')).toEqual({ retention_days: 30 })
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Erase now (4 shipments)' }))
    expect(await screen.findByText('Erased the details of 4 shipments.')).toBeInTheDocument()
  })

  it('a store adds a webhook and tests it', async () => {
    const hook = {
      id: 'a0000000-0000-4000-8000-000000000001',
      url: 'https://tienda.example.com/hooks',
      secret: 'f'.repeat(64),
      is_active: true,
      created_at: '2026-12-19T12:00:00Z',
      last_attempt_at: null,
      last_status: null,
      last_error: null,
    }
    let hooks: unknown[] = []
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([]),
      'GET /api/webhooks': () => Response.json(hooks),
      'POST /api/webhooks': () => {
        hooks = [hook]
        return Response.json(hook, { status: 201 })
      },
      [`POST /api/webhooks/${hook.id}/test`]: Response.json({ status: 204, error: null }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByText('Notices to your online store (webhooks)'))
    await userEvent.type(await screen.findByLabelText('Webhook address'), hook.url)
    await userEvent.click(screen.getByRole('button', { name: 'Add' }))
    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/webhooks')).toEqual({ url: hook.url })
    })
    expect(await screen.findByText('f'.repeat(64))).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Test' }))
    expect(await screen.findByText('It answered 204.')).toBeInTheDocument()
  })

  it('an admin optimizes a courier route and sees how much shorter it is', async () => {
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'admin' })),
      'GET /api/privacy': Response.json({ retention_days: null, erasable_now: 0 }),
      'GET /api/shifts': Response.json([]),
      'GET /api/zones': Response.json([]),
      'GET /api/users': Response.json([user({ id: 7, role: 'courier', full_name: 'Bruno Díaz' })]),
      'GET /api/shipments': Response.json([
        shipment({ status: 'assigned', courier_id: 7, stop: 1 }),
        shipment({ id: crypto.randomUUID(), status: 'assigned', courier_id: 7, stop: 2 }),
      ]),
      'POST /api/routes/optimize': Response.json({
        shipments: [],
        meters_before: 12_400,
        meters_after: 8_300,
        unlocated: 1,
      }),
    })
    renderApp('/admin')

    await userEvent.click(await screen.findByRole('button', { name: 'Optimize route' }))

    expect(
      await screen.findByText(
        'Route reordered: 12 km → 8.3 km in a straight line 1 stop without a map point went last, by its window',
      ),
    ).toBeInTheDocument()
    expect(bodyOf(fetchMock, 'POST /api/routes/optimize')).toEqual({ courier_id: 7 })
  })

  it('a courier marks a package loaded in the vehicle and sees how many are left', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'assigned', stop: 1 }),
        shipment({
          id: crypto.randomUUID(),
          status: 'assigned',
          stop: 2,
          loaded_at: '2026-12-19T08:00:00Z',
        }),
      ]),
      [`PUT /api/shipments/${id}/load`]: Response.json(
        shipment({ id, status: 'assigned', loaded_at: '2026-12-19T08:05:00Z' }),
      ),
    })
    renderApp('/courier')

    expect(await screen.findByText('1 of 2 packages loaded in the vehicle')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take it out of the vehicle' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Mark as loaded' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `PUT /api/shipments/${id}/load`)).toEqual({ loaded: true })
    })
  })

  it('a customer orders a pickup at an address, with nothing to collect', async () => {
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([]),
      'POST /api/shipments': Response.json(shipment({ kind: 'pickup' }), { status: 201 }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'New shipment' }))
    await userEvent.type(screen.getByLabelText('Recipient'), 'Mi local')
    await userEvent.type(screen.getByLabelText('Address'), 'Av. Santa Fe 900')
    await userEvent.type(screen.getByLabelText('District'), 'Retiro')
    await userEvent.type(screen.getByLabelText('City'), 'Ciudad de Buenos Aires')
    await userEvent.type(screen.getByLabelText('Collect on delivery (optional)'), '500')
    await userEvent.click(screen.getByLabelText(/^Pickup:/))
    expect(screen.queryByLabelText('Collect on delivery (optional)')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/shipments')).toMatchObject({
        kind: 'pickup',
        cod_minor: null,
      })
    })
  })

  it('a customer asks to collect a delivered package back', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([shipment({ id, status: 'delivered' })]),
      [`POST /api/shipments/${id}/return-request`]: Response.json(
        shipment({ kind: 'pickup', return_of_id: id }),
        { status: 201 },
      ),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'Ask to collect it back' }))
    fireEvent.change(screen.getByLabelText('Deliver from'), { target: { value: '14:00' } })
    await userEvent.click(screen.getByRole('button', { name: 'Ask for the return' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/return-request`)).toEqual({
        window_start: '14:00',
        window_end: '18:00',
      })
    })
  })

  it('a return already asked for shows instead of the button, and pickups are marked', async () => {
    const id = crypto.randomUUID()
    mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'delivered' }),
        shipment({ kind: 'pickup', return_of_id: id, recipient: 'De vuelta' }),
      ]),
    })
    renderApp('/app')

    expect(
      await screen.findByText('Return requested: it shows in your list as a pickup.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Return')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ask to collect it back' })).not.toBeInTheDocument()
  })

  it('a customer books a later day, urgent, with a photo required', async () => {
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([]),
      'POST /api/shipments': Response.json(shipment(), { status: 201 }),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'New shipment' }))
    await userEvent.type(screen.getByLabelText('Recipient'), 'Pedro Gómez')
    await userEvent.type(screen.getByLabelText('Address'), 'Av. Santa Fe 900')
    await userEvent.type(screen.getByLabelText('District'), 'Retiro')
    await userEvent.type(screen.getByLabelText('City'), 'Ciudad de Buenos Aires')
    fireEvent.change(screen.getByLabelText('Delivery day'), { target: { value: '2030-01-15' } })
    await userEvent.click(screen.getByLabelText('Urgent: the courier goes there first'))
    await userEvent.click(screen.getByLabelText('Photo required on delivery'))
    await userEvent.click(screen.getByRole('button', { name: 'Create shipment' }))

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, 'POST /api/shipments')).toMatchObject({
        delivery_date: '2030-01-15',
        urgent: true,
        requires_photo: true,
        requires_signature: false,
        requires_adult: false,
      })
    })
  })

  it('the customer sees how many stops come before theirs', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([
        shipment({ status: 'assigned', stops_before: 2 }),
        shipment({
          id: crypto.randomUUID(),
          status: 'assigned',
          stops_before: 0,
          recipient: 'Ana',
        }),
      ]),
    })
    renderApp('/app')

    expect(
      await screen.findByText('The courier has 2 deliveries before this one.'),
    ).toBeInTheDocument()
    expect(screen.getByText("It's the courier's next stop.")).toBeInTheDocument()
  })

  it('a courier confirms the recipient is of age when the delivery asks for it', async () => {
    const id = crypto.randomUUID()
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user({ role: 'courier' })),
      'GET /api/shifts': Response.json([]),
      'GET /api/shipments': Response.json([
        shipment({ id, status: 'out_for_delivery', requires_adult: true, urgent: true }),
      ]),
      [`POST /api/shipments/${id}/events`]: Response.json(shipment({ id, status: 'delivered' })),
    })
    renderApp('/courier')

    expect(await screen.findByText('Urgent')).toBeInTheDocument()
    expect(screen.getByText('Needs checking the recipient is of age')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Delivered' }))
    await userEvent.type(screen.getByLabelText('Received by'), 'Lucía')
    const confirm = screen.getByRole('button', { name: 'Confirm delivery' })
    expect(confirm).toBeDisabled()
    await userEvent.click(screen.getByLabelText('I checked the recipient is of age'))
    await userEvent.click(confirm)

    await vi.waitFor(() => {
      expect(bodyOf(fetchMock, `POST /api/shipments/${id}/events`)).toMatchObject({
        action: 'deliver',
        adult_checked: true,
      })
    })
  })

  it('the history shows who received it and the proof', async () => {
    const delivered = shipment({
      status: 'delivered',
      history: [
        event({ status: 'created' }),
        event({
          id: 'e9',
          status: 'delivered',
          by_role: 'courier',
          received_by: 'Lucía',
          has_photo: true,
        }),
      ],
    })
    mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json([delivered]),
    })
    renderApp('/app')

    await userEvent.click(await screen.findByRole('button', { name: 'Show history' }))

    expect(screen.getByText('Received by Lucía')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Photo of the delivery' })).toHaveAttribute(
      'src',
      `/api/shipments/${delivered.id}/events/e9/proofs/photo`,
    )
    expect(
      screen.queryByRole('img', { name: 'Signature of the recipient' }),
    ).not.toBeInTheDocument()

    // A file that can't be loaded says so instead of showing a broken image.
    fireEvent.error(screen.getByRole('img', { name: 'Photo of the delivery' }))
    expect(
      screen.getByText(
        "Photo of the delivery: Couldn't load this file. Reload the page to try again.",
      ),
    ).toBeInTheDocument()
  })

  it('a list that cannot be read says why', async () => {
    mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      'GET /api/shipments': Response.json({ detail: 'teapot' }, { status: 418 }),
    })
    renderApp('/app')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Something went wrong (error 418). Reload the page and try again.',
    )
  })

  it('a customer reads the conversation and answers with a quick reply', async () => {
    localStorage.clear()
    const one = shipment({
      message_count: 1,
      messages_from_others: 1,
      last_message_at: '2026-11-09T12:00:00Z',
    })
    let messages = [
      {
        id: 'm1',
        author_id: 9,
        author_role: 'courier',
        author_name: 'Martín Gómez',
        body: 'Voy en camino.',
        created_at: '2026-11-09T12:00:00Z',
      },
    ]
    const fetchMock = mockFetch({
      ...health,
      'GET /api/auth/me': Response.json(user()),
      // Your own message adds to the count but isn't news to you.
      'GET /api/shipments': () => Response.json([{ ...one, message_count: messages.length }]),
      [`GET /api/shipments/${one.id}/messages`]: () => Response.json(messages),
      [`POST /api/shipments/${one.id}/messages`]: (init) => {
        const sent = JSON.parse(init?.body as string) as { id: string; body: string }
        const message = {
          id: sent.id,
          author_id: 1,
          author_role: 'customer',
          author_name: 'Ana Ruiz',
          body: sent.body,
          created_at: '2026-11-09T12:05:00Z',
        }
        messages = [...messages, message]
        return Response.json(message, { status: 201 })
      },
    })
    renderApp('/app')

    const open = await screen.findByRole('button', { name: /Messages \(1\)/ })
    expect(within(open).getByText('1 new')).toBeInTheDocument()
    await userEvent.click(open)

    expect(await screen.findByText('Voy en camino.')).toBeInTheDocument()
    expect(screen.getByText(/Martín Gómez · Courier/)).toBeInTheDocument()
    await userEvent.click(
      screen.getByRole('button', { name: 'You can leave it with the doorman.' }),
    )

    expect(await screen.findByText(/^You · Customer/)).toBeInTheDocument()
    expect(bodyOf(fetchMock, `POST /api/shipments/${one.id}/messages`)).toMatchObject({
      body: 'You can leave it with the doorman.',
    })
    await userEvent.click(screen.getByRole('button', { name: 'Hide messages' }))
    expect(await screen.findByRole('button', { name: /Messages \(2\)/ })).toBeInTheDocument()
    expect(screen.queryByText(/new$/)).not.toBeInTheDocument()
  })
})

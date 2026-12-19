import { describe, expect, it } from 'vitest'
import { parseCsv, shipmentsFromCsv } from './csv'

describe('csv', () => {
  it('reads quoted cells and semicolons', () => {
    expect(parseCsv('a;b\n"x; ""y""";2\r\n\n')).toEqual([
      ['a', 'b'],
      ['x; "y"', '2'],
    ])
  })

  it('turns a sheet into shipments with defaults', () => {
    const result = shipmentsFromCsv(
      'Destinatario,Direccion,Barrio,Ciudad,Bultos,Desde,Hasta,Cobrar,Dia\n' +
        'Ana,Perú 100,San Telmo,CABA,2,9:00,13:00,"12500,50",2030-01-15\n' +
        'Luis,Bolívar 9,San Telmo,CABA,,,,,\n',
    )
    expect(result).toEqual({
      shipments: [
        expect.objectContaining({
          recipient: 'Ana',
          packages: 2,
          window_start: '09:00:00',
          window_end: '13:00:00',
          cod_minor: 1_250_050,
          delivery_date: '2030-01-15',
        }),
        expect.objectContaining({
          recipient: 'Luis',
          packages: 1,
          window_start: '09:00:00',
          window_end: '18:00:00',
          cod_minor: null,
          delivery_date: null,
        }),
      ],
    })
  })

  it('says which row and column are wrong', () => {
    expect(shipmentsFromCsv('recipient,address,district\nAna,x,y')).toEqual({
      problem: { row: 1, column: 'city' },
    })
    expect(shipmentsFromCsv('recipient,address,district,city,packages\nAna,x,y,z,0')).toEqual({
      problem: { row: 2, column: 'packages' },
    })
    expect(
      shipmentsFromCsv('recipient,address,district,city,desde,hasta\nAna,x,y,z,14:00,10:00'),
    ).toEqual({ problem: { row: 2, column: 'window_end' } })
  })
})

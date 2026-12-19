import type { ShipmentCreate } from '../../api/generated/model'
import { toMinor } from './format'

/** Splits CSV text into rows of cells: commas or semicolons, quoted cells with "" for a quote. */
export function parseCsv(text: string): string[][] {
  const firstLine = text.split(/\r?\n/, 1)[0] ?? ''
  const separator =
    (firstLine.match(/;/g)?.length ?? 0) > (firstLine.match(/,/g)?.length ?? 0) ? ';' : ','
  const rows: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < text.length; i++) {
    const c = text.charAt(i)
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        cell += '"'
        i++
      } else if (c === '"') {
        quoted = false
      } else {
        cell += c
      }
    } else if (c === '"') {
      quoted = true
    } else if (c === separator) {
      row.push(cell)
      cell = ''
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++
      row.push(cell)
      rows.push(row)
      row = []
      cell = ''
    } else {
      cell += c
    }
  }
  if (cell !== '' || row.length > 0) {
    row.push(cell)
    rows.push(row)
  }
  return rows.filter((r) => r.some((c) => c.trim() !== ''))
}

/** The columns a spreadsheet may have, by any of their names (Spanish or English, any case). */
const COLUMNS = {
  recipient: ['recipient', 'destinatario', 'nombre'],
  address: ['address', 'direccion', 'dirección'],
  district: ['district', 'barrio'],
  city: ['city', 'ciudad'],
  phone: ['phone', 'telefono', 'teléfono'],
  window_start: ['window_start', 'desde'],
  window_end: ['window_end', 'hasta'],
  packages: ['packages', 'bultos'],
  notes: ['notes', 'indicaciones', 'notas'],
  delivery_date: ['delivery_date', 'dia', 'día', 'fecha'],
  cod: ['cod', 'cobrar'],
} as const
type Column = keyof typeof COLUMNS

export type ImportProblem = { row: number; column: Column | 'header' }

/** The shipments of a spreadsheet, or the first problem found (row numbered as in the sheet). */
export function shipmentsFromCsv(
  text: string,
): { shipments: ShipmentCreate[] } | { problem: ImportProblem } {
  const [header, ...rows] = parseCsv(text)
  if (!header) return { problem: { row: 1, column: 'header' } }
  const names = header.map((h) => h.trim().toLowerCase())
  const index = Object.fromEntries(
    (Object.keys(COLUMNS) as Column[]).map((key) => [
      key,
      names.findIndex((n) => (COLUMNS[key] as readonly string[]).includes(n)),
    ]),
  ) as Record<Column, number>
  for (const required of ['recipient', 'address', 'district', 'city'] as const) {
    if (index[required] < 0) return { problem: { row: 1, column: required } }
  }
  const shipments: ShipmentCreate[] = []
  for (const [n, cells] of rows.entries()) {
    const row = n + 2
    const get = (key: Column) => (index[key] >= 0 ? (cells[index[key]] ?? '').trim() : '')
    for (const required of ['recipient', 'address', 'district', 'city'] as const) {
      if (!get(required)) return { problem: { row, column: required } }
    }
    const time = (key: Column, fallback: string) => {
      const value = get(key) || fallback
      return /^\d{1,2}:\d{2}$/.test(value) ? `${value.padStart(5, '0')}:00` : null
    }
    const start = time('window_start', '09:00')
    const end = time('window_end', '18:00')
    if (!start) return { problem: { row, column: 'window_start' } }
    if (!end || end < start) return { problem: { row, column: 'window_end' } }
    const packages = get('packages') ? Number(get('packages')) : 1
    if (!Number.isInteger(packages) || packages < 1 || packages > 99) {
      return { problem: { row, column: 'packages' } }
    }
    const day = get('delivery_date')
    if (day && !/^\d{4}-\d{2}-\d{2}$/.test(day))
      return { problem: { row, column: 'delivery_date' } }
    const cod = get('cod') ? toMinor(get('cod')) : null
    if (get('cod') && cod === null) return { problem: { row, column: 'cod' } }
    shipments.push({
      recipient: get('recipient'),
      address: get('address'),
      district: get('district'),
      city: get('city'),
      phone: get('phone') || null,
      window_start: start,
      window_end: end,
      packages,
      notes: get('notes') || null,
      delivery_date: day || null,
      cod_minor: cod,
    })
  }
  return { shipments }
}

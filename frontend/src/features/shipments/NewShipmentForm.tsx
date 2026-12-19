import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import type { ShipmentCreate } from '../../api/generated/model'
import { FormField } from '../auth/FormField'
import type { ValidationKey } from '../auth/schemas'
import { toMinor } from './format'

const m = (key: ValidationKey) => ({ message: key })
const text = (max: number) => z.string().trim().min(1, m('required')).max(max, m('tooLong'))

// Same limits as the API (backend/app/schemas.py).
const schema = z
  .object({
    recipient: text(120),
    address: text(200),
    district: text(120),
    city: text(120),
    phone: z.string().trim().max(40, m('tooLong')),
    windowStart: z.string().min(1, m('required')),
    windowEnd: z.string().min(1, m('required')),
    packages: z
      .string()
      .regex(/^\d{1,2}$/, m('packages'))
      .transform(Number)
      .refine((n) => n >= 1, m('packages')),
    notes: z.string().trim().max(500, m('tooLong')),
    cod: z.string().refine((v) => v.trim() === '' || toMinor(v) !== null, m('amount')),
    pickup: z.boolean(),
    deliveryDate: z.string().min(1, m('required')),
    urgent: z.boolean(),
    requiresPhoto: z.boolean(),
    requiresSignature: z.boolean(),
    requiresAdult: z.boolean(),
  })
  .refine((v) => v.windowStart < v.windowEnd, { path: ['windowEnd'], ...m('windowOrder') })

type Values = z.input<typeof schema>

/** Today on this device's calendar, as the date input writes it. */
function localToday(): string {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${String(now.getFullYear())}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export function NewShipmentForm({
  onSubmit,
  onCancel,
  pending,
}: {
  onSubmit: (data: ShipmentCreate) => void
  onCancel: () => void
  pending: boolean
}) {
  const { t } = useTranslation()
  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
  } = useForm<Values, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      city: '',
      phone: '',
      windowStart: '09:00',
      windowEnd: '18:00',
      packages: '1',
      notes: '',
      cod: '',
      pickup: false,
      deliveryDate: localToday(),
      urgent: false,
      requiresPhoto: false,
      requiresSignature: false,
      requiresAdult: false,
    },
  })
  const pickup = useWatch({ control, name: 'pickup' })
  return (
    <form
      className="card border border-base-300 bg-base-100"
      noValidate
      onSubmit={(event) => {
        void handleSubmit((v) => {
          onSubmit({
            id: crypto.randomUUID(),
            recipient: v.recipient,
            address: v.address,
            district: v.district,
            city: v.city,
            phone: v.phone || null,
            window_start: v.windowStart,
            window_end: v.windowEnd,
            packages: v.packages,
            notes: v.notes || null,
            // A pickup collects nothing from anyone.
            cod_minor: v.pickup ? null : toMinor(v.cod),
            kind: v.pickup ? 'pickup' : 'delivery',
            delivery_date: v.deliveryDate,
            urgent: v.urgent,
            requires_photo: v.requiresPhoto,
            requires_signature: v.requiresSignature,
            // A pickup hands nothing over: there is no age to check.
            requires_adult: !v.pickup && v.requiresAdult,
          })
        })(event)
      }}
    >
      <div className="card-body grid gap-3 sm:grid-cols-2">
        <h2 className="card-title sm:col-span-2">{t('shipments.new.title')}</h2>
        <FormField
          label={t('shipments.fields.recipient')}
          error={errors.recipient?.message}
          {...register('recipient')}
        />
        <FormField
          label={t('shipments.fields.phone')}
          type="tel"
          autoComplete="tel"
          error={errors.phone?.message}
          {...register('phone')}
        />
        <FormField
          label={t('shipments.fields.address')}
          autoComplete="street-address"
          error={errors.address?.message}
          {...register('address')}
        />
        <FormField
          label={t('shipments.fields.district')}
          error={errors.district?.message}
          {...register('district')}
        />
        <FormField
          label={t('shipments.fields.city')}
          autoComplete="address-level2"
          error={errors.city?.message}
          {...register('city')}
        />
        <FormField
          label={t('shipments.fields.packages')}
          type="number"
          min={1}
          max={99}
          error={errors.packages?.message}
          {...register('packages')}
        />
        <FormField
          label={t('shipments.fields.windowStart')}
          type="time"
          error={errors.windowStart?.message}
          {...register('windowStart')}
        />
        <FormField
          label={t('shipments.fields.windowEnd')}
          type="time"
          error={errors.windowEnd?.message}
          {...register('windowEnd')}
        />
        <div className="sm:col-span-2">
          <FormField
            label={t('shipments.fields.notes')}
            error={errors.notes?.message}
            {...register('notes')}
          />
        </div>
        <FormField
          label={t('shipments.fields.deliveryDate')}
          type="date"
          min={localToday()}
          error={errors.deliveryDate?.message}
          {...register('deliveryDate')}
        />
        <fieldset className="flex flex-col gap-1 sm:col-span-2">
          <legend className="text-sm font-medium">{t('shipments.fields.options')}</legend>
          {(
            [
              ['urgent', 'shipments.fields.urgent'],
              ['requiresPhoto', 'shipments.fields.requiresPhoto'],
              ['requiresSignature', 'shipments.fields.requiresSignature'],
              ['requiresAdult', 'shipments.fields.requiresAdult'],
            ] as const
          ).map(([name, label]) =>
            name === 'requiresAdult' && pickup ? null : (
              <label key={name} className="flex cursor-pointer items-center gap-2">
                <input type="checkbox" className="checkbox checkbox-sm" {...register(name)} />
                <span className="text-sm">{t(label)}</span>
              </label>
            ),
          )}
        </fieldset>
        <label className="flex cursor-pointer items-center gap-2 sm:col-span-2">
          <input type="checkbox" className="checkbox checkbox-sm" {...register('pickup')} />
          <span className="text-sm">{t('shipments.fields.pickup')}</span>
        </label>
        {pickup ? null : (
          <FormField
            label={t('shipments.fields.cod')}
            inputMode="decimal"
            error={errors.cod?.message}
            {...register('cod')}
          />
        )}
        <div className="flex gap-2 sm:col-span-2">
          <button type="submit" className="btn btn-primary" disabled={pending}>
            {t('shipments.new.submit')}
          </button>
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            {t('shipments.cancel')}
          </button>
        </div>
      </div>
    </form>
  )
}

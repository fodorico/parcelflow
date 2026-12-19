import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  getListMessagesQueryKey,
  getListShipmentsQueryKey,
  sendMessage,
  useListMessages,
} from '../../api/generated/api'
import type { Role, ShipmentRead } from '../../api/generated/model'
import { useCurrentUser } from '../auth/session'
import { ErrorAlert } from './ErrorAlert'
import { formatTime } from './format'
import { markSeen } from './unread'

type Quick =
  'onMyWay' | 'atTheDoor' | 'nobodyAnswers' | 'leaveWithDoorman' | 'callOnArrival' | 'checking'

const QUICK: Record<Role, Quick[]> = {
  courier: ['onMyWay', 'atTheDoor', 'nobodyAnswers'],
  customer: ['leaveWithDoorman', 'callOnArrival'],
  admin: ['checking'],
}

/** The shipment's conversation between its customer, its courier and the admins, read again
 * every 10 seconds while open. */
export function Conversation({ shipment }: { shipment: ShipmentRead }) {
  const { t, i18n } = useTranslation()
  const user = useCurrentUser()
  const queryClient = useQueryClient()
  const messages = useListMessages(shipment.id, { query: { refetchInterval: 10_000 } })
  const [text, setText] = useState('')
  const send = useMutation({
    mutationFn: (body: string) => sendMessage(shipment.id, { id: crypto.randomUUID(), body }),
    onSuccess: async () => {
      setText('')
      await queryClient.invalidateQueries({ queryKey: getListMessagesQueryKey(shipment.id) })
      await queryClient.invalidateQueries({ queryKey: getListShipmentsQueryKey() })
    },
  })
  const list = messages.data ?? []
  const fromOthers = list.filter((m) => m.author_id !== user?.id).length

  // What's on screen counts as read; your own messages were never news.
  useEffect(() => {
    markSeen(shipment.id, fromOthers)
  }, [shipment.id, fromOthers])

  const submit = (body: string) => {
    const trimmed = body.trim()
    if (trimmed && !send.isPending) send.mutate(trimmed)
  }

  return (
    <section className="flex flex-col gap-3" aria-label={t('messages.title')}>
      {list.length === 0 && messages.isSuccess ? (
        <p className="text-sm text-base-content/80">{t('messages.empty')}</p>
      ) : null}
      <ol className="flex flex-col" aria-live="polite">
        {list.map((message) => {
          const mine = user != null && message.author_id === user.id
          return (
            <li key={message.id} className={`chat ${mine ? 'chat-end' : 'chat-start'}`}>
              <div className="chat-header text-xs">
                {mine ? t('messages.you') : message.author_name} ·{' '}
                {t(`roles.${message.author_role}`)} ·{' '}
                <time dateTime={message.created_at}>
                  {formatTime(message.created_at, i18n.language)}
                </time>
              </div>
              <div
                className={`chat-bubble whitespace-pre-wrap break-words ${mine ? 'chat-bubble-primary' : ''}`}
              >
                {message.body}
              </div>
            </li>
          )
        })}
      </ol>
      <ErrorAlert error={send.error ?? messages.error} />
      {user ? (
        <div className="flex flex-wrap gap-2" aria-label={t('messages.quick')}>
          {QUICK[user.role].map((key) => (
            <button
              key={key}
              type="button"
              className="btn btn-outline btn-xs"
              disabled={send.isPending}
              onClick={() => {
                submit(t(`messages.quickReplies.${key}`))
              }}
            >
              {t(`messages.quickReplies.${key}`)}
            </button>
          ))}
        </div>
      ) : null}
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          submit(text)
        }}
      >
        <label className="flex flex-1 flex-col gap-1">
          <span className="sr-only">{t('messages.label')}</span>
          <textarea
            className="textarea w-full"
            rows={2}
            maxLength={1000}
            placeholder={t('messages.placeholder')}
            value={text}
            onChange={(event) => {
              setText(event.target.value)
            }}
            onKeyDown={(event) => {
              // Enter sends; Shift+Enter starts a new line.
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                submit(text)
              }
            }}
          />
        </label>
        <button type="submit" className="btn btn-primary" disabled={!text.trim() || send.isPending}>
          {t('messages.send')}
        </button>
      </form>
    </section>
  )
}

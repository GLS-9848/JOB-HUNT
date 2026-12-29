import { useQuery } from '@tanstack/react-query'
import { Bell, CalendarDays, Clock, MailCheck, Search, Star } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Empty, Failed, PageHead, Skeleton } from '@/components/ui'
import { api } from '@/lib/api'
import { cn, dateTime } from '@/lib/format'
import { useAction, useMe } from '@/lib/queries'
import type { Notice } from '@/lib/types'

const ICON: Record<string, typeof Bell> = { new_jobs: Search, excellent_match: Star, deadline: Clock, interview: CalendarDays, follow_up: MailCheck }

export default function NotificationsPage() {
  const me = useMe()
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ unread: number; items: Notice[] }>('/notifications') })
  const read = useAction((ids: string[] | null) => api('/notifications/read', { body: { ids } }), { refresh: ['notifications', 'me'] })
  return (
    <>
      <PageHead title="Notifications" action={!!q.data?.unread && <Button variant="outline" busy={read.isPending} onClick={() => read.mutate(null)}>Mark all as read</Button>}>
        {me.data?.email_connected ? 'These are also sent by email as you chose.' : 'Email is not set up on this server, so notifications appear only here.'} <Link className="text-violet underline" to="/settings?tab=notifications">Change what you receive</Link>
      </PageHead>
      {q.isPending ? <Skeleton className="h-64" /> : !q.data ? <Failed error={q.error} retry={() => q.refetch()} /> : !q.data.items.length ? (
        <Empty icon={Bell} title="Nothing yet">You will hear about new matches after each daily search, and about interviews, deadlines and follow-ups from your tracker.</Empty>
      ) : (
        <ul className="divide-y border-y">
          {q.data.items.map((n) => {
            const Icon = ICON[n.type] ?? Bell
            return (
              <li key={n.id}>
                <Link to={n.link ?? '/notifications'} onClick={() => !n.read_at && read.mutate([n.id])} className={cn('flex gap-4 px-3 py-4 hover:bg-wash', !n.read_at && 'bg-violet-soft/60')}>
                  <Icon className="mt-0.5 size-5 shrink-0 text-violet" />
                  <span className="min-w-0 flex-1"><span className={cn('block', !n.read_at && 'font-semibold')}>{n.title}{!n.read_at && <span className="sr-only"> (unread)</span>}</span><span className="block text-muted">{n.body}</span>
                    <span className="mt-1 block text-sm text-muted">{dateTime(n.created_at)}{n.email_status === 'sent' && ', emailed'}{n.email_status === 'failed' && ', email could not be sent'}</span></span>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}

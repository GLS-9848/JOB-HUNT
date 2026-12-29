import { useQuery } from '@tanstack/react-query'
import { CalendarDays } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { InterviewForm } from '@/components/InterviewForm'
import { Button, Dialog, Empty, Failed, PageHead, Skeleton } from '@/components/ui'
import { api } from '@/lib/api'
import { time } from '@/lib/format'
import type { Interview } from '@/lib/types'

const FORMAT = { video: 'Video call', phone: 'Phone call', in_person: 'In person' }
const RESULT = { scheduled: 'Waiting for a result', passed: 'Passed', failed: 'Not passed', cancelled: 'Cancelled' }
const link = (s: string) => /^https?:\/\/\S+$/.test(s.trim())

export default function InterviewsPage() {
  const q = useQuery({ queryKey: ['interviews'], queryFn: () => api<Interview[]>('/interviews') })
  const [edit, setEdit] = useState<Interview | null>(null)
  const now = Date.now()
  const next = q.data?.filter((i) => i.outcome === 'scheduled' && +new Date(i.scheduled_at) > now) ?? []
  const past = (q.data?.filter((i) => !next.includes(i)) ?? []).reverse()
  const list = (items: Interview[]) => (
    <ul className="divide-y border-y">
      {items.map((i) => {
        const d = new Date(i.scheduled_at)
        return (
          <li key={i.id} className="flex flex-wrap items-start gap-x-6 gap-y-3 py-5">
            <time dateTime={i.scheduled_at} className="w-24 shrink-0"><span className="block text-2xl leading-tight font-semibold">{d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</span><span className="text-muted">{time(i.scheduled_at)}</span></time>
            <div className="min-w-48 flex-1">
              <p className="text-[17px] font-medium">{i.title}</p><p>{i.company}</p>
              <p className="mt-1 text-sm text-muted">{i.round_name}, {FORMAT[i.mode].toLowerCase()}{i.interviewer && ` with ${i.interviewer}`}{items === past && `. ${RESULT[i.outcome]}`}</p>
              {i.place && <p className="mt-1 text-sm break-words">{link(i.place) ? <a className="text-violet underline" href={i.place.trim()} target="_blank" rel="noopener noreferrer">Join the meeting</a> : i.place}</p>}
              {i.feedback && <p className="mt-2 text-sm whitespace-pre-line">{i.feedback}</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              {items === next && i.job_id && <Button asChild size="sm"><Link to={`/assistant?job=${i.job_id}&action=interview_questions`}>Practise questions</Link></Button>}
              <Button size="sm" variant="outline" onClick={() => setEdit(i)}>{items === next ? 'Edit' : 'Add feedback'}</Button>
            </div>
          </li>
        )
      })}
    </ul>
  )
  return (
    <>
      <PageHead title="Interview preparation">Your schedule, practice questions for each role, and what you learned afterwards.</PageHead>
      {q.isPending ? <Skeleton className="h-64" /> : !q.data ? <Failed error={q.error} retry={() => q.refetch()} /> : !q.data.length ? (
        <Empty icon={CalendarDays} title="No interviews yet" action={<><Button asChild><Link to="/applications">Open my applications</Link></Button><Button asChild variant="outline"><Link to="/assistant">Practise with the assistant</Link></Button></>}>Open an application and add an interview. You will get a reminder the day before and two hours before.</Empty>
      ) : (
        <div className="space-y-10">
          <section><h2 className="mb-3 text-xl">Coming up</h2>{next.length ? list(next) : <p className="text-muted">Nothing scheduled.</p>}</section>
          {past.length > 0 && <section><h2 className="mb-3 text-xl">Past</h2>{list(past)}</section>}
        </div>
      )}
      <Dialog open={!!edit} onOpenChange={() => setEdit(null)} title="Interview" description={edit ? `${edit.title}, ${edit.company}` : ''}>{edit && <InterviewForm application={edit.application_id} interview={edit} onDone={() => setEdit(null)} />}</Dialog>
    </>
  )
}

import { useState, type FormEvent } from 'react'
import { api } from '@/lib/api'
import { useAction } from '@/lib/queries'
import type { Interview } from '@/lib/types'
import { Button, Field, Input, Select, Textarea } from './ui'

const AFTER = ['applications', 'application', 'dashboard', 'interviews', 'jobs']
const local = (iso?: string) => {
  if (!iso) return ''
  const d = new Date(iso)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export function InterviewForm({ application, interview: i, onDone }: { application: string; interview?: Interview; onDone: () => void }) {
  const [sure, setSure] = useState(false)
  const save = useAction((body: object) => (i ? api(`/interviews/${i.id}`, { method: 'PUT', body }) : api(`/applications/${application}/interviews`, { body })), { done: 'Interview saved', refresh: AFTER, onDone })
  const del = useAction(() => api(`/interviews/${i!.id}`, { method: 'DELETE' }), { done: 'Interview removed', refresh: AFTER, onDone })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    save.mutate({ ...f, scheduled_at: new Date(f.scheduled_at).toISOString() })
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Round"><Input name="round_name" required maxLength={120} defaultValue={i?.round_name} placeholder="Technical round" /></Field>
        <Field label="Date and time"><Input type="datetime-local" name="scheduled_at" required defaultValue={local(i?.scheduled_at)} /></Field>
        <Field label="Format"><Select name="mode" defaultValue={i?.mode ?? 'video'}><option value="video">Video call</option><option value="phone">Phone call</option><option value="in_person">In person</option></Select></Field>
        <Field label="Interviewer"><Input name="interviewer" maxLength={200} defaultValue={i?.interviewer} /></Field>
      </div>
      <Field label="Meeting link or address"><Input name="place" maxLength={1000} defaultValue={i?.place} /></Field>
      {i && <><Field label="Result"><Select name="outcome" defaultValue={i.outcome}><option value="scheduled">Scheduled</option><option value="passed">Passed</option><option value="failed">Not passed</option><option value="cancelled">Cancelled</option></Select></Field>
        <Field label="Feedback"><Textarea name="feedback" maxLength={10000} defaultValue={i.feedback} /></Field></>}
      <div className="flex flex-wrap gap-2"><Button type="submit" busy={save.isPending}>Save interview</Button><Button variant="outline" onClick={onDone}>Cancel</Button>
        {i && <Button variant="ghost" className="ml-auto" busy={del.isPending} onClick={() => (sure ? del.mutate() : setSure(true))}>{sure ? 'Select again to remove' : 'Remove'}</Button>}</div>
    </form>
  )
}

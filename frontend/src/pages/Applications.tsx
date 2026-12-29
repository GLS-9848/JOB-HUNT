import { DndContext, DragOverlay, KeyboardSensor, MouseSensor, TouchSensor, useDraggable, useDroppable, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Download, ExternalLink, Paperclip, Plus, Trash2 } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { InterviewForm } from '@/components/InterviewForm'
import { Button, Dialog, Failed, Field, Input, PageHead, Select, Skeleton, Tabs, TabPanel, Textarea } from '@/components/ui'
import { api, message } from '@/lib/api'
import { cn, date, dateTime, fileSize } from '@/lib/format'
import { useAction, useBoard } from '@/lib/queries'
import type { Application, Board, Interview, Status } from '@/lib/types'

const AFTER = ['applications', 'application', 'dashboard', 'jobs', 'job', 'interviews']

export default function ApplicationsPage() {
  const board = useBoard()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const [adding, setAdding] = useState(false)
  const [drag, setDrag] = useState<Application | null>(null)
  const sensors = useSensors(useSensor(MouseSensor, { activationConstraint: { distance: 6 } }), useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }), useSensor(KeyboardSensor))
  const open = params.get('open')
  const show = (id: string | null) => setParams((p) => { if (id) p.set('open', id); else p.delete('open'); return p }, { replace: true })

  const move = async (a: Application, status: Status) => {
    if (a.status === status) return
    const old = qc.getQueryData<Board>(['applications'])
    // Move the card at once, and put it back if the server refuses.
    const position = Date.now() / 1000
    qc.setQueryData<Board>(['applications'], (b) => b && { ...b, applications: b.applications.map((x) => (x.id === a.id ? { ...x, status, position } : x)).sort((x, y) => y.position - x.position) })
    try {
      await api(`/applications/${a.id}`, { method: 'PATCH', body: { status, position } })
      toast.success(`Moved to ${board.data!.statuses.find((s) => s.key === status)!.label}`)
    } catch (e) {
      qc.setQueryData(['applications'], old)
      toast.error(message(e))
    }
    AFTER.forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
  }
  const drop = (e: DragEndEvent) => {
    setDrag(null)
    const a = board.data?.applications.find((x) => x.id === e.active.id)
    if (a && e.over) move(a, e.over.id as Status)
  }
  return (
    <>
      <PageHead title="My applications" action={<Button onClick={() => setAdding(true)}><Plus /> Add application</Button>}>Drag a card to change its status, or open it to add details.</PageHead>
      {board.isPending ? <div className="flex gap-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-80 w-64 shrink-0" />)}</div> : !board.data ? <Failed error={board.error} retry={() => board.refetch()} /> : (
        <DndContext sensors={sensors} onDragStart={(e) => setDrag(board.data.applications.find((x) => x.id === e.active.id) ?? null)} onDragEnd={drop} onDragCancel={() => setDrag(null)}>
          <div className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-4 sm:-mx-8 sm:snap-none sm:px-8" tabIndex={0} role="group" aria-label="Application board">
            {board.data.statuses.map((s) => <Column key={s.key} id={s.key} label={s.label} items={board.data.applications.filter((a) => a.status === s.key)} statuses={board.data.statuses} onOpen={show} onMove={move} />)}
          </div>
          <DragOverlay dropAnimation={null}>{drag && <div className="rotate-2 rounded-md border bg-white p-3 shadow-xl"><p className="font-medium">{drag.title}</p><p className="text-sm text-muted">{drag.company}</p></div>}</DragOverlay>
        </DndContext>
      )}
      <AddApplication open={adding} onOpenChange={setAdding} />
      {open && board.data && <Details id={open} statuses={board.data.statuses} onClose={() => show(null)} onMove={move} />}
    </>
  )
}

function Column({ id, label, items, statuses, onOpen, onMove }: { id: Status; label: string; items: Application[]; statuses: Board['statuses']; onOpen: (id: string) => void; onMove: (a: Application, s: Status) => void }) {
  const { setNodeRef, isOver } = useDroppable({ id })
  return (
    <section ref={setNodeRef} aria-label={label} className={cn('flex min-h-72 w-[78vw] max-w-72 shrink-0 snap-center flex-col rounded-lg p-2.5 transition-colors sm:w-60', isOver ? 'bg-violet-soft ring-2 ring-violet/40' : 'bg-wash')}>
      <h2 className="flex justify-between px-1 pb-2.5 text-[15px]">{label}<span className="font-normal text-muted tabular-nums">{items.length}</span></h2>
      <ul className="flex-1 space-y-2">{items.map((a) => <Card key={a.id} a={a} statuses={statuses} onOpen={onOpen} onMove={onMove} />)}</ul>
    </section>
  )
}

function Card({ a, statuses, onOpen, onMove }: { a: Application; statuses: Board['statuses']; onOpen: (id: string) => void; onMove: (a: Application, s: Status) => void }) {
  const { setNodeRef, listeners, isDragging } = useDraggable({ id: a.id })
  const next = a.interviews.find((i) => i.outcome === 'scheduled' && new Date(i.scheduled_at) > new Date())
  return (
    <li ref={setNodeRef} {...listeners} className={cn('cursor-grab touch-manipulation rounded-md border bg-white p-3', isDragging && 'opacity-40')}>
      <button type="button" className="text-left font-medium hover:text-violet hover:underline" onClick={() => onOpen(a.id)}>{a.title}</button>
      <p className="text-sm">{a.company}</p>
      <div className="mt-1.5 space-y-0.5 text-sm text-muted">
        {a.score !== null && <p>{a.score}% match</p>}
        {next && <p className="flex items-center gap-1.5 text-ink"><CalendarDays className="size-3.5" /> {dateTime(next.scheduled_at)}</p>}
        {a.applied_on ? <p>Applied {date(a.applied_on)}</p> : a.deadline && <p>Closes {date(a.deadline)}</p>}
      </div>
      <select aria-label={`Status of ${a.title} at ${a.company}`} value={a.status} onMouseDown={(e) => e.stopPropagation()} onTouchStart={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()} onChange={(e) => onMove(a, e.target.value as Status)} className="mt-2 w-full rounded border bg-white px-1.5 py-1 text-sm">
        {statuses.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
      </select>
    </li>
  )
}

function AddApplication({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const add = useAction((body: Record<string, unknown>) => api('/applications', { body }), { done: 'Application added', refresh: AFTER, onDone: () => onOpenChange(false) })
  const submit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); add.mutate(Object.fromEntries(new FormData(e.currentTarget))) }
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Add application" description="For a job you found or applied to somewhere else.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Job title"><Input name="title" required maxLength={400} /></Field><Field label="Company"><Input name="company" required maxLength={300} /></Field>
        <Field label="Location"><Input name="location" maxLength={400} /></Field><Field label="Link"><Input name="url" type="url" placeholder="https://" /></Field>
        <Field label="Status"><Select name="status" defaultValue="applied"><option value="interested">Interested</option><option value="applied">Applied</option><option value="assessment">Assessment</option><option value="interview">Interview scheduled</option></Select></Field>
        <Button type="submit" busy={add.isPending}>Add application</Button>
      </form>
    </Dialog>
  )
}

function Details({ id, statuses, onClose, onMove }: { id: string; statuses: Board['statuses']; onClose: () => void; onMove: (a: Application, s: Status) => void }) {
  const q = useQuery({ queryKey: ['application', id], queryFn: () => api<Application>(`/applications/${id}`), retry: false })
  const [tab, setTab] = useState('details')
  const a = q.data
  return (
    <Dialog side open onOpenChange={(o) => !o && onClose()} title={a?.title ?? 'Application'} description={a ? `${a.company}${a.location ? `, ${a.location}` : ''}` : undefined}>
      {q.isPending ? <Skeleton className="h-72" /> : !a ? <Failed error={q.error} /> : (
        <>
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <Field label="Status" className="w-52"><Select value={a.status} onChange={(e) => onMove(a, e.target.value as Status)}>{statuses.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</Select></Field>
            {a.url && <Button asChild variant="outline"><a href={a.url} target="_blank" rel="noopener noreferrer">Listing <ExternalLink /></a></Button>}
            {a.job_id && <Button asChild variant="ghost"><Link to={`/jobs/${a.job_id}`}>See match{a.score !== null ? ` (${a.score}%)` : ''}</Link></Button>}
          </div>
          <Tabs value={tab} onChange={setTab} tabs={[{ value: 'details', label: 'Details' }, { value: 'interviews', label: `Interviews (${a.interviews.length})` }, { value: 'files', label: `Files (${a.documents.length})` }, { value: 'history', label: 'History' }]}>
            <TabPanel value="details" className="pt-5"><DetailForm key={a.updated_at} a={a} onClose={onClose} /></TabPanel>
            <TabPanel value="interviews" className="pt-5"><Interviews a={a} /></TabPanel>
            <TabPanel value="files" className="pt-5"><Files a={a} /></TabPanel>
            <TabPanel value="history" className="pt-5"><ol className="space-y-4 border-l-2 pl-4">{a.events?.map((e) => <li key={e.id}><p>{e.text}</p><p className="text-sm text-muted">{dateTime(e.at)}</p></li>)}</ol></TabPanel>
          </Tabs>
        </>
      )}
    </Dialog>
  )
}

function DetailForm({ a, onClose }: { a: Application; onClose: () => void }) {
  const [sure, setSure] = useState(false)
  const save = useAction((body: Record<string, unknown>) => api(`/applications/${a.id}`, { method: 'PATCH', body }), { done: 'Application saved', refresh: AFTER })
  const del = useAction(() => api(`/applications/${a.id}`, { method: 'DELETE' }), { done: 'Application deleted', refresh: ['applications', 'dashboard', 'jobs', 'job', 'interviews'], onDone: onClose })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    save.mutate(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, ['applied_on', 'deadline', 'follow_up_on'].includes(k) ? v || null : v])))
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Applied on"><Input type="date" name="applied_on" defaultValue={a.applied_on ?? ''} /></Field><Field label="Deadline"><Input type="date" name="deadline" defaultValue={a.deadline ?? ''} /></Field>
        <Field label="Follow up on"><Input type="date" name="follow_up_on" defaultValue={a.follow_up_on ?? ''} /></Field>
      </div>
      <Field label="Recruiter name"><Input name="recruiter_name" defaultValue={a.recruiter_name ?? ''} maxLength={200} /></Field>
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Recruiter email"><Input type="email" name="recruiter_email" defaultValue={a.recruiter_email ?? ''} /></Field><Field label="Recruiter phone"><Input type="tel" name="recruiter_phone" defaultValue={a.recruiter_phone ?? ''} maxLength={40} /></Field></div>
      <Field label="Notes"><Textarea name="notes" defaultValue={a.notes} maxLength={20000} /></Field>
      <Field label="Feedback received"><Textarea name="feedback" defaultValue={a.feedback} maxLength={20000} /></Field>
      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <Button type="submit" busy={save.isPending}>Save application</Button>
        {sure ? <span className="flex items-center gap-2">Delete everything here? <Button size="sm" variant="danger" busy={del.isPending} onClick={() => del.mutate()}>Delete</Button><Button size="sm" variant="outline" onClick={() => setSure(false)}>Keep</Button></span> : <Button variant="ghost" onClick={() => setSure(true)}><Trash2 /> Delete</Button>}
      </div>
    </form>
  )
}

function Interviews({ a }: { a: Application }) {
  const [edit, setEdit] = useState<Interview | 'new' | null>(a.interviews.length ? null : 'new')
  return (
    <div className="space-y-4">
      {a.interviews.length > 0 && (
        <ul className="divide-y border-y">
          {a.interviews.map((i) => (
            <li key={i.id} className="flex items-start justify-between gap-3 py-3">
              <div><p className="font-medium">{i.round_name}</p><p className="text-sm text-muted">{dateTime(i.scheduled_at)}{i.outcome !== 'scheduled' && `, ${i.outcome}`}</p>{i.feedback && <p className="mt-1 text-sm whitespace-pre-line">{i.feedback}</p>}</div>
              <Button size="sm" variant="outline" onClick={() => setEdit(i)}>Edit</Button>
            </li>
          ))}
        </ul>
      )}
      {edit ? <InterviewForm key={edit === 'new' ? 'new' : edit.id} application={a.id} interview={edit === 'new' ? undefined : edit} onDone={() => setEdit(null)} /> : <Button variant="outline" onClick={() => setEdit('new')}><Plus /> Add interview</Button>}
    </div>
  )
}

function Files({ a }: { a: Application }) {
  const input = useRef<HTMLInputElement>(null)
  const up = useAction((f: File) => { const b = new FormData(); b.append('file', f); return api(`/applications/${a.id}/documents`, { body: b }) }, { done: 'File uploaded', refresh: AFTER })
  const del = useAction((id: string) => api(`/documents/${id}`, { method: 'DELETE' }), { done: 'File deleted', refresh: AFTER })
  return (
    <div className="space-y-4">
      <p className="text-muted">Keep offer letters and other files here. They are encrypted and only you can open them.</p>
      {a.documents.length > 0 && (
        <ul className="divide-y border-y">
          {a.documents.map((d) => (
            <li key={d.id} className="flex items-center gap-2 py-2.5"><Paperclip className="size-4 shrink-0 text-muted" /><span className="min-w-0 flex-1"><span className="block truncate">{d.filename}</span><span className="text-sm text-muted">{fileSize(d.size_bytes)}, {date(d.created_at)}</span></span>
              <Button asChild size="icon" variant="ghost"><a href={`/api/documents/${d.id}/file`} aria-label={`Download ${d.filename}`}><Download /></a></Button><Button size="icon" variant="ghost" busy={del.isPending && del.variables === d.id} aria-label={`Delete ${d.filename}`} onClick={() => del.mutate(d.id)}><Trash2 /></Button></li>
          ))}
        </ul>
      )}
      <input ref={input} type="file" accept=".pdf,.docx,.png,.jpg,.jpeg" className="hidden" aria-label="File to upload" onChange={(e) => { if (e.target.files?.[0]) up.mutate(e.target.files[0]); e.target.value = '' }} />
      <Button variant="outline" busy={up.isPending} onClick={() => input.current?.click()}><Paperclip /> Upload offer letter or file</Button>
    </div>
  )
}

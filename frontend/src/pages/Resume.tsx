import { Download, FileUp, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type DragEvent, type ReactNode } from 'react'
import { useBlocker } from 'react-router-dom'
import { Button, Dialog, Failed, Field, Input, Note, PageHead, Panel, Select, Skeleton, TagInput, Textarea } from '@/components/ui'
import { api } from '@/lib/api'
import { ago, cn, fileSize, plural } from '@/lib/format'
import { useAction, useMe, useMeta, useProfile, useResumes } from '@/lib/queries'
import type { Meta, Profile, Resume } from '@/lib/types'

const AFTER = ['profile', 'resumes', 'dashboard', 'jobs', 'job', 'me']

export default function ResumePage() {
  const profile = useProfile()
  const resumes = useResumes()
  const meta = useMeta()
  const me = useMe()
  const main = resumes.data?.find((r) => r.is_primary)
  return (
    <>
      <PageHead title="My resume">Your resume fills in your profile. Job scores come from the profile, so correct anything that was read wrongly.</PageHead>
      <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-[1fr_340px]">
        <div className="min-w-0 space-y-8">
          <Upload first={!resumes.data?.length} ai={!!(me.data?.ai_connected && me.data.ai_consent)} />
          {profile.isPending || meta.isPending ? <Skeleton className="h-96" /> : profile.data && meta.data ? <ProfileForm key={JSON.stringify(profile.data)} profile={profile.data} meta={meta.data} /> : <Failed error={profile.error ?? meta.error} retry={() => { profile.refetch(); meta.refetch() }} />}
        </div>
        <aside className="space-y-8 lg:order-none">
          {resumes.isPending ? <Skeleton className="h-40" /> : <Files list={resumes.data ?? []} />}
          {main && <Advice r={main} />}
        </aside>
      </div>
    </>
  )
}

function Upload({ first, ai }: { first: boolean; ai: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const up = useAction((f: File) => {
    const body = new FormData()
    body.append('file', f)
    return api<Resume>('/resumes', { body })
  }, { done: (r) => r.notice || 'Resume read. Check your profile below.', refresh: AFTER })
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (e.dataTransfer.files[0]) up.mutate(e.dataTransfer.files[0])
  }
  return (
    <div onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop}
      className={cn('flex flex-wrap items-center justify-between gap-4 rounded-lg border-2 border-dashed px-6 py-6 transition-colors', over ? 'border-violet bg-violet-soft' : 'border-[#c9cfe3] bg-wash')}>
      <div>
        <h2 className="text-lg">{up.isPending ? 'Reading your resume' : first ? 'Upload your resume' : 'Upload a newer resume'}</h2>
        <p className="mt-0.5 text-muted">{up.isPending ? (ai ? 'The AI reader can take up to a minute.' : 'This takes a few seconds.') : 'PDF or DOCX, up to 5 MB. Drop the file here or choose it.'}</p>
      </div>
      <input ref={input} type="file" accept=".pdf,.docx" className="hidden" aria-label="Resume file" onChange={(e) => { if (e.target.files?.[0]) up.mutate(e.target.files[0]); e.target.value = '' }} />
      <Button busy={up.isPending} variant={first ? 'primary' : 'outline'} onClick={() => input.current?.click()}>{!up.isPending && <FileUp />} Choose file</Button>
    </div>
  )
}

function Files({ list }: { list: Resume[] }) {
  const [replace, setReplace] = useState<Resume | null>(null)
  const [gone, setGone] = useState<Resume | null>(null)
  const apply = useAction((r: Resume) => api(`/resumes/${r.id}/apply`, { method: 'POST' }), { done: 'Profile replaced', refresh: AFTER, onDone: () => setReplace(null) })
  const del = useAction((r: Resume) => api(`/resumes/${r.id}`, { method: 'DELETE' }), { done: 'Resume deleted', refresh: AFTER, onDone: () => setGone(null) })
  if (!list.length) return null
  return (
    <section>
      <h2 className="text-xl">Files</h2>
      <ul className="mt-2 divide-y border-y">
        {list.map((r) => (
          <li key={r.id} className="py-3">
            <p className="font-medium break-words">{r.filename}</p>
            <p className="text-sm text-muted">{r.is_primary && <span className="font-medium text-violet">In use. </span>}{fileSize(r.size_bytes)}, uploaded {ago(r.created_at)}, read {r.parsed_by === 'ai' ? 'with AI' : 'without AI'}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => setReplace(r)}>Use to replace profile</Button>
              <Button size="icon" variant="ghost" asChild><a href={`/api/resumes/${r.id}/file`} aria-label={`Download ${r.filename}`}><Download /></a></Button>
              <Button size="icon" variant="ghost" aria-label={`Delete ${r.filename}`} onClick={() => setGone(r)}><Trash2 /></Button>
            </div>
          </li>
        ))}
      </ul>
      <Dialog open={!!replace} onOpenChange={() => setReplace(null)} title="Replace your profile?" description={replace?.filename}>
        <p>Your skills, work history and other details will be replaced with what this resume says. Edits you made by hand will be lost.</p>
        <div className="mt-5 flex gap-2"><Button busy={apply.isPending} onClick={() => apply.mutate(replace!)}>Replace profile</Button><Button variant="outline" onClick={() => setReplace(null)}>Keep my profile</Button></div>
      </Dialog>
      <Dialog open={!!gone} onOpenChange={() => setGone(null)} title="Delete this resume?" description={gone?.filename}>
        <p>The file will be removed for good. Your profile stays as it is.</p>
        <div className="mt-5 flex gap-2"><Button variant="danger" busy={del.isPending} onClick={() => del.mutate(gone!)}>Delete resume</Button><Button variant="outline" onClick={() => setGone(null)}>Keep it</Button></div>
      </Dialog>
    </section>
  )
}

function Advice({ r }: { r: Resume }) {
  const { missing_skills: miss = [], improvements: tips = [], jobs_considered: n = 0 } = r.analysis
  return (
    <>
      <section>
        <h2 className="text-xl">Skills to consider learning</h2>
        {miss.length ? (
          <>
            <p className="mt-1 text-sm text-muted">Not on your profile, but named in the {plural(n, 'open job')} closest to the roles you want. Add any you already have.</p>
            <ul className="mt-3 space-y-2">{miss.map((m) => <li key={m.skill}><span className="flex justify-between gap-3"><span>{m.skill}</span><span className="text-sm text-muted tabular-nums">{m.share}% of jobs</span></span><span className="mt-1 block h-1.5 rounded-r bg-violet" style={{ width: `${m.share}%` }} /></li>)}</ul>
          </>
        ) : <p className="mt-1 text-muted">{n ? 'Nothing stands out. Your skills cover what similar jobs ask for.' : 'Add preferred job titles and run a search. The jobs found will show which skills are in demand.'}</p>}
      </section>
      {tips.length > 0 && <section><h2 className="text-xl">Ways to improve your resume</h2><ul className="mt-2 divide-y border-y">{tips.map((t) => <li key={t.title} className="py-3"><p className="font-medium">{t.title}</p><p className="mt-0.5 text-sm text-muted">{t.detail}</p></li>)}</ul></section>}
    </>
  )
}

const Group = ({ title, children }: { title: string; children: ReactNode }) => <Panel className="p-5 sm:p-6"><h2 className="mb-4 text-lg">{title}</h2><div className="space-y-4">{children}</div></Panel>

/** Repeating entries such as jobs or degrees. */
function Rows<T extends object>({ items, onChange, blank, add, children }: { items: T[]; onChange: (v: T[]) => void; blank: T; add: string; children: (item: T, set: (p: Partial<T>) => void) => ReactNode }) {
  return (
    <>
      {items.map((it, i) => (
        <div key={i} className="relative border-b pb-5">
          <div className="space-y-3 pr-10">{children(it, (p) => onChange(items.map((x, n) => (n === i ? { ...x, ...p } : x))))}</div>
          <Button size="icon" variant="ghost" className="absolute top-0 right-0" aria-label={`Remove entry ${i + 1}`} onClick={() => onChange(items.filter((_, n) => n !== i))}><Trash2 /></Button>
        </div>
      ))}
      <Button variant="outline" size="sm" onClick={() => onChange([...items, blank])}><Plus /> {add}</Button>
    </>
  )
}

function ProfileForm({ profile, meta }: { profile: Profile; meta: Meta }) {
  const [p, setP] = useState(profile)
  const dirty = JSON.stringify(p) !== JSON.stringify(profile)
  const set = (patch: Partial<Profile>) => setP((o) => ({ ...o, ...patch }))
  const save = useAction(() => {
    const { completeness: _c, ...body } = p
    return api('/profile', { method: 'PUT', body: Object.fromEntries(Object.entries(body).map(([k, v]) => [k, v === null && ['full_name', 'contact_email', 'phone', 'location', 'headline', 'summary'].includes(k) ? '' : v])) })
  }, { done: 'Profile saved and jobs rescored', refresh: AFTER })
  const blocker = useBlocker(dirty && !save.isPending)
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])
  const names = (k: 'technical' | 'professional') => p.skills.filter((s) => s.kind === k).map((s) => s.name)
  const setSkills = (kind: 'technical' | 'professional') => (v: string[]) => set({ skills: [...p.skills.filter((s) => s.kind !== kind), ...v.map((name) => ({ name, kind }))] })
  const text = (k: 'full_name' | 'contact_email' | 'phone' | 'location' | 'headline', label: string, extra: object = {}) => <Field label={label}><Input value={p[k] ?? ''} onChange={(e) => set({ [k]: e.target.value })} {...extra} /></Field>
  const number = (v: string) => (v === '' ? null : Number(v))
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }} className="space-y-5">
      <Group title="Skills">
        <Field label="Technical skills" hint="Type a skill and press Enter."><TagInput value={names('technical')} onChange={setSkills('technical')} suggestions={meta.skills.filter((s) => s.kind === 'technical').map((s) => s.name)} placeholder="Python, Excel, AutoCAD" max={100} /></Field>
        <Field label="Professional skills"><TagInput value={names('professional')} onChange={setSkills('professional')} suggestions={meta.skills.filter((s) => s.kind === 'professional').map((s) => s.name)} placeholder="Project Management, Negotiation" max={50} /></Field>
      </Group>
      <Group title="Experience">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Total experience in years"><Input type="number" min={0} max={60} step={0.1} value={p.experience_years ?? ''} onChange={(e) => set({ experience_years: number(e.target.value) })} /></Field>
          {text('headline', 'Current or latest job title')}
        </div>
        <Field label="Industries you have worked in"><TagInput value={p.industries} onChange={(v) => set({ industries: v.filter((x) => meta.industries.includes(x)) })} suggestions={meta.industries} placeholder="Choose from the list" max={10} /></Field>
        <Rows items={p.work_history} onChange={(v) => set({ work_history: v })} blank={{ title: '', company: '', start: '', end: '', description: '' }} add="Add a job">
          {(w, s) => (
            <>
              <div className="grid gap-3 sm:grid-cols-2"><Field label="Title"><Input value={w.title} maxLength={200} onChange={(e) => s({ title: e.target.value })} /></Field><Field label="Company"><Input value={w.company} maxLength={200} onChange={(e) => s({ company: e.target.value })} /></Field>
                <Field label="Start"><Input value={w.start} placeholder="2022-01" maxLength={20} onChange={(e) => s({ start: e.target.value })} /></Field><Field label="End"><Input value={w.end} placeholder="2024-03 or present" maxLength={20} onChange={(e) => s({ end: e.target.value })} /></Field></div>
              <Field label="What you did"><Textarea value={w.description} maxLength={3000} onChange={(e) => s({ description: e.target.value })} /></Field>
            </>
          )}
        </Rows>
      </Group>
      <Group title="Education and certifications">
        <Field label="Highest qualification"><Select value={p.education_level ?? ''} onChange={(e) => set({ education_level: number(e.target.value) })}><option value="">Choose</option>{meta.degrees.map((d) => <option key={d.level} value={d.level}>{d.name}</option>)}</Select></Field>
        <Rows items={p.education} onChange={(v) => set({ education: v })} blank={{ qualification: '', institution: '', year: '' }} add="Add a qualification">
          {(x, s) => <div className="grid gap-3 sm:grid-cols-[1.3fr_1.3fr_90px]"><Field label="Qualification"><Input required value={x.qualification} maxLength={300} onChange={(e) => s({ qualification: e.target.value })} /></Field><Field label="Institution"><Input value={x.institution} maxLength={300} onChange={(e) => s({ institution: e.target.value })} /></Field><Field label="Year"><Input value={x.year} maxLength={20} onChange={(e) => s({ year: e.target.value })} /></Field></div>}
        </Rows>
        <Field label="Certifications"><TagInput value={p.certifications} onChange={(v) => set({ certifications: v })} max={40} /></Field>
      </Group>
      <Group title="Projects">
        <Rows items={p.projects} onChange={(v) => set({ projects: v })} blank={{ name: '', description: '' }} add="Add a project">
          {(x, s) => <><Field label="Project name"><Input required value={x.name} maxLength={200} onChange={(e) => s({ name: e.target.value })} /></Field><Field label="Description"><Textarea value={x.description} maxLength={2000} onChange={(e) => s({ description: e.target.value })} /></Field></>}
        </Rows>
      </Group>
      <Group title="Contact details and availability">
        <div className="grid gap-4 sm:grid-cols-2">
          {text('full_name', 'Full name')}{text('contact_email', 'Email on resume', { type: 'email' })}{text('phone', 'Phone', { type: 'tel' })}{text('location', 'Current location')}
          <Field label="Notice period in days"><Input type="number" min={0} max={365} value={p.notice_period_days ?? ''} onChange={(e) => set({ notice_period_days: number(e.target.value) })} /></Field>
          <Field label="Available from"><Input type="date" value={p.available_from ?? ''} onChange={(e) => set({ available_from: e.target.value || null })} /></Field>
        </div>
        <Field label="Links"><TagInput value={p.links} onChange={(v) => set({ links: v })} placeholder="linkedin.com/in/you" max={10} /></Field>
        <Field label="Professional summary"><Textarea value={p.summary ?? ''} maxLength={4000} onChange={(e) => set({ summary: e.target.value })} /></Field>
      </Group>
      <div className={cn('flex flex-wrap items-center gap-3 rounded-lg', dirty && 'sticky bottom-4 z-10 border bg-white px-5 py-3 shadow-lg')}>
        <Button type="submit" busy={save.isPending} disabled={!dirty}>Save profile</Button>
        {dirty && <><Button variant="outline" onClick={() => setP(profile)}>Discard changes</Button><span className="text-muted">You have unsaved changes</span></>}
      </div>
      <Dialog open={blocker.state === 'blocked'} onOpenChange={() => blocker.reset?.()} title="Leave without saving?">
        <Note tone="warn">Your changes to this profile are not saved.</Note>
        <div className="mt-5 flex gap-2"><Button onClick={() => blocker.reset?.()}>Stay here</Button><Button variant="outline" onClick={() => blocker.proceed?.()}>Leave</Button></div>
      </Dialog>
    </form>
  )
}

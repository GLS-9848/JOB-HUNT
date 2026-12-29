import { Bookmark, BriefcaseBusiness, Clock, ExternalLink, EyeOff, MapPin, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/lib/api'
import { ago, cn, experience, MODES, salary } from '@/lib/format'
import { useAction, useHideJob, useSaveJob } from '@/lib/queries'
import type { Job } from '@/lib/types'
import { MatchChip } from './match'
import { Button, Dialog } from './ui'

export function Logo({ job, className }: { job: Pick<Job, 'company' | 'logo_url'>; className?: string }) {
  const [broken, setBroken] = useState(false)
  const base = cn('size-11 shrink-0 rounded-md border bg-white', className)
  if (job.logo_url && !broken) return <img src={job.logo_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} className={cn(base, 'object-contain p-1')} />
  return <div aria-hidden className={cn(base, 'grid place-items-center border-transparent bg-navy-soft font-semibold text-navy')}>{job.company.replace(/[^\p{L}\p{N}]/gu, '').charAt(0).toUpperCase() || '?'}</div>
}

/** Opens the original listing, then asks whether an application was sent, so the tracker stays right. */
export function ApplyButton({ job, size, className }: { job: Job; size?: 'sm' | 'md'; className?: string }) {
  const [asking, setAsking] = useState(false)
  const applied = useAction(() => api('/applications', { body: { job_id: job.id, status: 'applied' } }), {
    done: 'Marked as applied', refresh: ['jobs', 'job', 'dashboard', 'applications'], onDone: () => setAsking(false),
  })
  const url = job.sources.find((s) => s.url)?.url
  const sent = job.application_status && !['interested', 'saved'].includes(job.application_status)
  if (sent) return <Button asChild size={size} variant="outline" className={className}><Link to="/applications">View application</Link></Button>
  return (
    <>
      {url ? (
        <Button asChild size={size} className={className}>
          <a href={url} target="_blank" rel="noopener noreferrer" onClick={() => setAsking(true)}>Apply now <ExternalLink /></a>
        </Button>
      ) : <Button size={size} className={className} onClick={() => setAsking(true)}>Mark as applied</Button>}
      <Dialog open={asking} onOpenChange={setAsking} title="Did you apply?" description={`${job.title} at ${job.company}`}>
        <p>{url ? 'The original listing opened in a new tab. ' : ''}If you sent an application, it will move to Applied in your tracker with today's date.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Button busy={applied.isPending} onClick={() => applied.mutate()}>Yes, I applied</Button>
          <Button variant="outline" onClick={() => setAsking(false)}>Not yet</Button>
        </div>
      </Dialog>
    </>
  )
}

export function SaveButton({ job, size }: { job: Job; size?: 'sm' | 'md' }) {
  const save = useSaveJob()
  return (
    <Button variant="outline" size={size} busy={save.isPending} aria-pressed={job.saved} onClick={() => save.mutate(job)}>
      {!save.isPending && <Bookmark className={job.saved ? 'fill-violet text-violet' : ''} />} {job.saved ? 'Saved' : 'Save job'}
    </Button>
  )
}

export function JobFacts({ job, className }: { job: Job; className?: string }) {
  const facts = [
    { icon: MapPin, text: [job.location, job.work_mode && !job.location.toLowerCase().includes(job.work_mode) ? MODES[job.work_mode] : null].filter(Boolean).join(', ') || 'Location not given' },
    { icon: BriefcaseBusiness, text: experience(job) ?? 'Experience not stated' },
    { icon: Wallet, text: salary(job) ?? 'Salary not stated' },
    { icon: Clock, text: job.posted_at ? `Posted ${ago(job.posted_at)}` : `Found ${ago(job.first_seen_at)}` },
  ]
  return (
    <ul className={cn('flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted', className)}>
      {facts.map((f, i) => <li key={i} className="flex min-w-0 items-center gap-1.5"><f.icon className="size-4 shrink-0" /><span className="line-clamp-1">{f.text}</span></li>)}
    </ul>
  )
}

export function SkillTags({ job, limit = 8 }: { job: Job; limit?: number }) {
  const have = new Set(job.match?.matching_skills)
  const skills = [...job.skills].sort((a, b) => Number(have.has(b.name)) - Number(have.has(a.name)))
  if (!skills.length) return null
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Skills">
      {skills.slice(0, limit).map((s) => (
        <li key={s.name} className={cn('rounded px-2 py-0.5 text-sm', job.match && have.has(s.name) ? 'bg-violet-soft text-[#4a39a8]' : 'bg-wash text-muted')}>
          {s.name}{job.match && <span className="sr-only">{have.has(s.name) ? ' (you have this)' : ' (missing)'}</span>}
        </li>
      ))}
      {skills.length > limit && <li className="px-1 py-0.5 text-sm text-muted">{skills.length - limit} more</li>}
    </ul>
  )
}

export function JobCard({ job }: { job: Job }) {
  const hide = useHideJob()
  return (
    <article className="border-b py-5 first:pt-0 last:border-0">
      <div className="flex gap-4">
        <Logo job={job} className="hidden sm:grid" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
            <div className="min-w-0">
              <h2 className="text-[17px] leading-snug"><Link to={`/jobs/${job.id}`} className="hover:text-violet hover:underline">{job.title}</Link></h2>
              <p className="mt-0.5">{job.company}</p>
            </div>
            {job.match ? <MatchChip match={job.match} /> : <span className="rounded-md bg-wash px-2.5 py-1 text-sm text-muted">Not scored yet</span>}
          </div>
          <JobFacts job={job} className="mt-2.5" />
          {job.summary && <p className="mt-2.5 line-clamp-2 max-w-3xl">{job.summary}</p>}
          <div className="mt-3"><SkillTags job={job} /></div>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <ApplyButton job={job} size="sm" />
            <SaveButton job={job} size="sm" />
            {job.match && (
              <Button variant="ghost" size="sm" onClick={() => hide.mutate({ id: job.id, hidden: !job.match!.hidden })}><EyeOff /> {job.match.hidden ? 'Show again' : 'Hide'}</Button>
            )}
            <span className="text-sm text-muted sm:ml-auto">
              {job.status === 'closed' && <strong className="font-medium text-bad">No longer open. </strong>}
              {job.status === 'unverified' && <strong className="font-medium text-warn">May have closed. </strong>}
              {job.mine ? 'Added by you' : `From ${job.sources.map((s) => s.name).join(' and ')}`}
            </span>
          </div>
        </div>
      </div>
    </article>
  )
}

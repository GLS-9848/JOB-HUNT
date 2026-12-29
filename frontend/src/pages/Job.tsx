import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, MessageSquareText, RefreshCw, Trash2 } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApplyButton, JobFacts, Logo, SaveButton } from '@/components/JobCard'
import { MatchBar, MatchBreakdown, MatchChip } from '@/components/match'
import { Button, Failed, Note, Panel, Skeleton } from '@/components/ui'
import { api } from '@/lib/api'
import { ago, date } from '@/lib/format'
import { useAction, useMe } from '@/lib/queries'
import type { Job } from '@/lib/types'

export function JobPage() {
  const { id } = useParams()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['job', id], queryFn: () => api<Job>(`/jobs/${id}`) })
  const verify = useAction(() => api<{ status: Job['status'] }>(`/jobs/${id}/verify`, { method: 'POST' }), {
    done: (r) => ({ open: 'Still open', closed: 'This job is no longer open', unverified: 'The site did not give a clear answer' })[r.status], refresh: ['job', 'jobs'],
  })
  const remove = useAction(() => api(`/jobs/${id}`, { method: 'DELETE' }), { done: 'Job removed', refresh: ['jobs', 'dashboard'], onDone: () => nav('/jobs') })
  if (q.isPending) return <div className="space-y-4"><Skeleton className="h-9 w-2/3" /><Skeleton className="h-6 w-1/2" /><Skeleton className="h-96" /></div>
  if (!q.data) return <Failed error={q.error} retry={() => q.refetch()} />
  const j = q.data
  const m = j.match
  const checkable = j.sources.some((s) => ['himalayas', 'remotive', 'arbeitnow', 'jobicy'].includes(s.id))
  return (
    <>
      <Button variant="ghost" size="sm" className="mb-4 -ml-3" onClick={() => (history.length > 1 ? nav(-1) : nav('/jobs'))}><ArrowLeft /> Back</Button>
      <div className="flex gap-4">
        <Logo job={j} className="hidden size-14 sm:grid" />
        <div className="min-w-0 flex-1">
          <h1 className="text-[26px] leading-tight sm:text-3xl">{j.title}</h1>
          <p className="mt-1 text-lg">{j.company}</p>
          <JobFacts job={j} className="mt-3" />
        </div>
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <ApplyButton job={j} /><SaveButton job={j} />
        <Button asChild variant="outline"><Link to={`/assistant?job=${j.id}`}><MessageSquareText /> Ask the assistant</Link></Button>
        {j.mine && <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}><Trash2 /> Remove</Button>}
      </div>
      {j.status === 'closed' && <Note tone="bad" className="mt-5">This job is no longer open.</Note>}
      {j.status === 'unverified' && <Note tone="warn" className="mt-5">This job has not been seen since {date(j.last_checked_at)} and may have closed. Open the original listing to check.</Note>}
      <div className="mt-8 grid items-start gap-10 lg:grid-cols-[1.35fr_1fr]">
        <section aria-labelledby="desc" className="order-2 lg:order-1">
          <h2 id="desc" className="text-xl">Job description</h2>
          {j.is_snippet && <Note className="mt-3">{j.sources[0]?.name} shares only the start of this description, so the score is based on limited text. Open the original for the full listing.</Note>}
          <div className="mt-3 max-w-[72ch] break-words whitespace-pre-line">{j.description || 'The source did not provide a description.'}</div>
          <dl className="mt-8 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 border-t pt-5 text-sm">
            {j.employment_type && <><dt className="text-muted">Type</dt><dd>{j.employment_type}</dd></>}
            {j.education && <><dt className="text-muted">Education</dt><dd>{j.education} or equivalent</dd></>}
            {!!j.industries?.length && <><dt className="text-muted">Industry</dt><dd>{j.industries.join(', ')}</dd></>}
            {j.deadline && <><dt className="text-muted">Closes</dt><dd>{date(j.deadline)}</dd></>}
            <dt className="text-muted">Source</dt>
            <dd>{j.sources.map((s) => <span key={s.id + s.url} className="block">{s.url ? <a className="text-violet underline" target="_blank" rel="noopener noreferrer" href={s.url}>Original on {s.name}</a> : s.name}{s.attribution && <span className="text-muted">. <a className="underline" target="_blank" rel="noopener noreferrer" href={s.homepage}>{s.attribution}</a></span>}</span>)}</dd>
            <dt className="text-muted">Last checked</dt>
            <dd>{ago(j.last_checked_at)}{checkable && <Button variant="link" className="ml-3 text-sm" busy={verify.isPending} onClick={() => verify.mutate()}><RefreshCw /> Check now</Button>}</dd>
          </dl>
        </section>
        <div className="order-1 lg:order-2">{m?.components ? <MatchPanel j={j} /> : <Note>Add your skills on <Link className="underline" to="/resume">My Resume</Link> to see how well this job fits you.</Note>}</div>
      </div>
    </>
  )
}

function MatchPanel({ j }: { j: Job }) {
  const me = useMe()
  const m = j.match!
  const analyse = useAction(() => api(`/jobs/${j.id}/analyse`, { method: 'POST' }), { done: 'Analysis ready', refresh: ['job'] })
  const ai = m.ai_analysis
  return (
    <Panel className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl">Your match</h2><MatchChip match={m} /></div>
      <MatchBar components={m.components!} tall className="mt-4" />
      <p className="mt-2 text-sm text-muted">Wider sections count for more.</p>
      <p className="mt-4 text-[17px] leading-snug font-medium">{m.recommendation}</p>
      {m.confidence !== 'high' && <p className="mt-1.5 text-sm text-muted">{m.confidence === 'low' ? 'Low confidence: the listing says little about what it needs.' : 'Medium confidence: some requirements are missing from the listing or were judged from the title.'}</p>}
      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <SkillList title="Skills you have" items={m.matching_skills} empty="None of the named skills are on your profile." on />
        <SkillList title="Skills you are missing" items={m.missing_skills} empty="None. You have every skill named." />
      </div>
      {m.experience_gap > 0 && <p className="mt-5"><strong className="font-medium">Experience gap:</strong> {m.experience_gap} {m.experience_gap === 1 ? 'year' : 'years'}</p>}
      <h3 className="mt-6 border-b pb-2">Why this score</h3>
      <MatchBreakdown components={m.components!} />
      <div className="mt-4 border-t pt-5">
        <h3>AI analysis</h3>
        {ai ? (
          <div className="mt-2 space-y-4">
            <p>{ai.summary}</p>
            {([['Strengths', ai.strengths], ['Concerns', ai.concerns], ['Before you apply', ai.advice]] as const).map(([t, xs]) => xs.length > 0 && <div key={t}><p className="font-medium">{t}</p><ul className="mt-1 list-disc space-y-1 pl-5">{xs.map((x) => <li key={x}>{x}</li>)}</ul></div>)}
            <Button size="sm" variant="outline" busy={analyse.isPending} onClick={() => analyse.mutate()}>Analyse again</Button>
          </div>
        ) : me.data?.ai_connected && me.data.ai_consent ? (
          <><p className="mt-1 mb-3 text-muted">Get a written view of your strengths, gaps and next steps for this job.</p><Button variant="accent" busy={analyse.isPending} onClick={() => analyse.mutate()}>{analyse.isPending ? 'Analysing' : 'Analyse this match'}</Button></>
        ) : (
          <p className="mt-1 text-muted">{me.data?.ai_connected ? <>AI processing is off for your account. <Link className="text-violet underline" to="/settings?tab=privacy">Turn it on</Link> for a written analysis.</> : <>No AI provider is connected. {me.data?.role === 'admin' ? <Link className="text-violet underline" to="/settings?tab=services">Add one</Link> : 'An administrator can add one'} for a written analysis. The score above does not need it.</>}</p>
        )}
      </div>
    </Panel>
  )
}

const SkillList = ({ title, items, empty, on }: { title: string; items: string[]; empty: string; on?: boolean }) => (
  <div>
    <h3 className="text-[15px]">{title}</h3>
    {items.length ? <ul className="mt-2 flex flex-wrap gap-1.5">{items.map((s) => <li key={s} className={on ? 'rounded bg-violet-soft px-2 py-0.5 text-sm text-[#4a39a8]' : 'rounded px-2 py-0.5 text-sm ring-1 ring-[#c9cfe3] ring-inset'}>{s}</li>)}</ul> : <p className="mt-1 text-sm text-muted">{empty}</p>}
  </div>
)

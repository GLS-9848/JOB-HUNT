import { CalendarDays, FileUp, RefreshCw, SearchX } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { JobFacts, Logo, SaveButton } from '@/components/JobCard'
import { MatchChip } from '@/components/match'
import { useSearch } from '@/components/useSearch'
import { Button, Empty, Failed, PageHead, Panel, Skeleton } from '@/components/ui'
import { ago, CATEGORY, cn, dateTime, hour, num, plural } from '@/lib/format'
import { useDashboard, useMe } from '@/lib/queries'
import type { Category, Dashboard } from '@/lib/types'

export function DashboardPage() {
  const me = useMe()
  const q = useDashboard()
  const search = useSearch()
  if (q.isPending) return <div className="space-y-6"><Skeleton className="h-10 w-72" /><Skeleton className="h-44" /><div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-64" /><Skeleton className="h-64" /></div></div>
  if (!q.data) return <Failed error={q.error} retry={() => q.refetch()} />
  const d = q.data
  const first = me.data?.full_name?.split(' ')[0]
  const s = d.stats
  const job = [
    { label: 'Jobs discovered', value: s.jobs, to: '/jobs' }, { label: 'New jobs today', value: s.new_today, to: '/jobs?sort=newest' },
    { label: 'Excellent matches', value: s.excellent, to: '/matches?band=excellent' }, { label: 'Strong matches', value: s.strong, to: '/matches?band=strong' },
  ]
  const app = [
    { label: 'Jobs saved', value: s.saved, to: '/saved' }, { label: 'Applications submitted', value: s.applied, to: '/applications' },
    { label: 'Interviews scheduled', value: s.interviews, to: '/interviews' }, { label: 'Rejected applications', value: s.rejected, to: '/applications' },
  ]
  return (
    <>
      <PageHead title={first ? `Hello, ${first}` : 'Dashboard'} action={<Button busy={search.running} onClick={() => search.start({})} disabled={!d.completeness.percent}>{!search.running && <RefreshCw />}{search.running ? 'Searching' : 'Search for new jobs'}</Button>}>
        {d.last_search ? `Last search ${ago(d.last_search.created_at)}${d.last_search.status === 'done' ? `, ${plural(d.last_search.jobs_new, 'new job')}` : ''}. ` : 'No search has run yet. '}
        {d.daily_search.enabled ? `The daily search runs at ${hour(d.daily_search.hour)}.` : 'The daily search is off.'}
      </PageHead>
      {d.completeness.todo.length > 0 && <SetupSteps c={d.completeness} />}
      <Panel className="overflow-hidden">
        <div className="grid grid-cols-2 lg:grid-cols-4">{job.map((x, i) => <Stat key={x.label} {...x} strong className={cn(i % 2 && 'border-l', i > 1 && 'border-t', 'lg:border-t-0', i > 0 && 'lg:border-l')} />)}</div>
        <div className="grid grid-cols-2 border-t bg-wash lg:grid-cols-4">{app.map((x, i) => <Stat key={x.label} {...x} className={cn(i % 2 && 'border-l', i > 1 && 'border-t', 'lg:border-t-0', i > 0 && 'lg:border-l')} />)}</div>
      </Panel>
      <div className="mt-8 grid items-start gap-x-10 gap-y-8 lg:grid-cols-[1.65fr_1fr]">
        <section aria-labelledby="top">
          <div className="mb-3 flex items-baseline justify-between"><h2 id="top" className="text-xl">Best matches to act on</h2><Link to="/matches" className="text-violet hover:underline">See all matches</Link></div>
          {d.top.length ? (
            <ul className="divide-y border-y">
              {d.top.map((j) => (
                <li key={j.id} className="flex gap-4 py-4">
                  <Logo job={j} className="hidden sm:grid" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5">
                      <div className="min-w-0"><Link to={`/jobs/${j.id}`} className="font-medium hover:text-violet hover:underline">{j.title}</Link><p>{j.company}</p></div>
                      <MatchChip match={j.match!} />
                    </div>
                    <JobFacts job={j} className="mt-2" />
                    <div className="mt-3 flex flex-wrap gap-2"><Button asChild size="sm"><Link to={`/jobs/${j.id}`}>See why it fits</Link></Button><SaveButton job={j} size="sm" /></div>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <Empty icon={SearchX} title="No matches of 60% or more yet" action={<Button asChild><Link to={d.completeness.percent < 60 ? '/resume' : '/jobs'}>{d.completeness.percent < 60 ? 'Complete your profile' : 'Search for jobs'}</Link></Button>}>
              Matches appear here once your profile has skills and a search has found jobs.
            </Empty>
          )}
        </section>
        <div className="space-y-8">
          <Bands d={d} />
          <PerDay days={d.per_day} />
          <section aria-labelledby="up">
            <h2 id="up" className="mb-3 text-xl">Upcoming interviews</h2>
            {d.interviews.length ? (
              <ul className="divide-y border-y">{d.interviews.map((i) => <li key={i.id} className="py-3"><Link to={`/applications?open=${i.application_id}`} className="font-medium hover:underline">{i.title}, {i.company}</Link><p className="text-sm text-muted">{i.round_name}, {dateTime(i.scheduled_at)}</p></li>)}</ul>
            ) : <p className="flex items-center gap-2 text-muted"><CalendarDays className="size-4" /> None scheduled.</p>}
          </section>
        </div>
      </div>
    </>
  )
}

function Stat({ label, value, to, strong, className }: { label: string; value: number; to: string; strong?: boolean; className?: string }) {
  return (
    <Link to={to} className={cn('block px-5 py-4 transition-colors hover:bg-violet-soft focus-visible:-outline-offset-2', className)}>
      <span className={cn('block leading-tight font-semibold tracking-tight tabular-nums', strong ? 'text-3xl' : 'text-2xl')}>{num(value)}</span>
      <span className="text-sm text-muted">{label}</span>
    </Link>
  )
}

function SetupSteps({ c }: { c: Dashboard['completeness'] }) {
  const where = (t: string) => (/preferred|remote/i.test(t) ? '/settings' : '/resume')
  return (
    <div className="mb-6 rounded-lg bg-violet-soft px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2"><FileUp className="size-5 text-violet" /> Finish your profile for better matches</h2>
        <span className="font-medium tabular-nums">{c.percent}% done</span>
      </div>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-white"><div className="h-full rounded-full bg-violet" style={{ width: `${c.percent}%` }} /></div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1">{c.todo.map((t) => <li key={t}><Link className="underline decoration-violet/50 underline-offset-4 hover:decoration-violet" to={where(t)}>{t}</Link></li>)}</ul>
    </div>
  )
}

function Bands({ d }: { d: Dashboard }) {
  const shown: Category[] = ['excellent', 'strong', 'moderate']
  const most = Math.max(1, ...shown.map((k) => d.bands[k]))
  return (
    <section aria-labelledby="bands">
      <h2 id="bands" className="mb-3 text-xl">Match quality</h2>
      <ul className="space-y-1">
        {shown.map((k) => (
          <li key={k}>
            <Link to={`/matches?band=${k}`} className="-mx-2 block rounded-md px-2 py-1.5 hover:bg-wash">
              <span className="flex justify-between gap-3"><span>{CATEGORY[k].label} <span className="text-sm text-muted">{CATEGORY[k].range}</span></span><span className="font-medium tabular-nums">{num(d.bands[k])}</span></span>
              <span className="mt-1 block h-2.5"><span className={cn('block h-full rounded-r', CATEGORY[k].bar)} style={{ width: d.bands[k] ? `max(4px, ${(100 * d.bands[k]) / most}%)` : 0 }} /></span>
            </Link>
          </li>
        ))}
      </ul>
      {d.bands.low > 0 && <p className="mt-2 text-sm text-muted">{plural(d.bands.low, 'other job')} scored below 60% and {d.bands.low === 1 ? 'is' : 'are'} not charted.</p>}
    </section>
  )
}

function PerDay({ days }: { days: Dashboard['per_day'] }) {
  const [at, setAt] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const most = Math.max(...days.map((x) => x.jobs))
  const step = 10 ** Math.floor(Math.log10(Math.max(1, most)))
  const top = Math.ceil(Math.max(4, most) / step) * step
  const day = (iso: string) => new Date(iso + 'T00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  const total = days.reduce((a, x) => a + x.jobs, 0)
  return (
    <section aria-labelledby="perday">
      <div className="flex items-baseline justify-between"><h2 id="perday" className="text-xl">Jobs found per day</h2>{total > 0 && <Button variant="link" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</Button>}</div>
      <p className="mb-3 text-sm text-muted">Last 14 days</p>
      {total === 0 ? <p className="text-muted">Nothing yet. Each search adds to this chart.</p> : table ? (
        <table className="w-full text-sm"><thead><tr className="border-b text-left text-muted"><th className="py-1.5 font-medium">Day</th><th className="text-right font-medium">Jobs</th><th className="text-right font-medium">75% or higher</th></tr></thead>
          <tbody>{days.map((x) => <tr key={x.date} className="border-b tabular-nums"><td className="py-1">{day(x.date)}</td><td className="text-right">{num(x.jobs)}</td><td className="text-right">{num(x.strong)}</td></tr>)}</tbody></table>
      ) : (
        <div className="relative" onMouseLeave={() => setAt(null)}>
          <div className="relative ml-10 flex h-36 items-end border-b border-[#c9cfe3]">
            {[1, 0.5].map((f) => <div key={f} className="absolute inset-x-0 border-t" style={{ bottom: `${f * 100}%` }}><span className="absolute -top-2.5 right-full pr-2 text-xs text-muted tabular-nums">{num(top * f)}</span></div>)}
            {days.map((x, i) => (
              <button key={x.date} type="button" aria-label={`${day(x.date)}: ${plural(x.jobs, 'job')}, ${x.strong} at 75% or higher`} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} className="relative flex h-full flex-1 items-end justify-center focus-visible:outline-offset-0">
                <span className={cn('w-[70%] max-w-6 rounded-t transition-colors', at === i ? 'bg-violet' : 'bg-navy')} style={{ height: x.jobs ? `max(3px, ${(100 * x.jobs) / top}%)` : 0 }} />
              </button>
            ))}
          </div>
          <div className="mt-1 ml-10 flex justify-between text-xs text-muted"><span>{day(days[0].date)}</span><span>Today</span></div>
          {at !== null && (
            <div role="status" className="pointer-events-none absolute -top-2 z-10 rounded-md bg-ink px-3 py-2 text-sm text-white shadow-lg" style={at > 6 ? { right: `${((13 - at) / 14) * 85 + 9}%` } : { left: `${(at / 14) * 85 + 18}%` }}>
              <p className="font-medium">{day(days[at].date)}</p><p>{plural(days[at].jobs, 'job')}</p><p>{days[at].strong} at 75% or higher</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

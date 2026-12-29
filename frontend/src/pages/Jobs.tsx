import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Bookmark, Plus, SearchX, SlidersHorizontal, Sparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { JobCard } from '@/components/JobCard'
import { useSearch } from '@/components/useSearch'
import { Button, Choices, Dialog, Empty, Failed, Field, Input, Note, PageHead, Select, Skeleton, TagInput, Tabs, Textarea } from '@/components/ui'
import { api } from '@/lib/api'
import { CATEGORY, num, plural } from '@/lib/format'
import { useAction, useDashboard, useMeta, usePreferences, useRefreshJobs, useSources } from '@/lib/queries'
import type { Category, Job, JobPage, Search, WorkMode } from '@/lib/types'

const CURRENCIES = ['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'CAD', 'AUD']
const FILTERS = ['title', 'company', 'location', 'experience', 'salary', 'skills', 'work_mode', 'min_match', 'posted_within', 'source', 'include_closed', 'hidden']

/** Filters live in the address bar, so a filtered list can be bookmarked and the back button works. */
function useFilters() {
  const [params, setParams] = useSearchParams()
  const set = (patch: Record<string, string | string[] | null>) =>
    setParams((old) => {
      const p = new URLSearchParams(old)
      if (!('page' in patch)) p.delete('page')
      for (const [k, v] of Object.entries(patch)) {
        p.delete(k)
        if (Array.isArray(v)) v.forEach((x) => p.append(k, x))
        else if (v) p.set(k, v)
      }
      return p
    }, { replace: !('page' in patch) })
  return { params, set, active: FILTERS.filter((k) => params.has(k)).length }
}

function JobList({ query, empty }: { query: Record<string, string | string[] | number | boolean | null>; empty: React.ReactNode }) {
  const { params, set } = useFilters()
  const page = Number(params.get('page') ?? 1)
  const q = useQuery({ queryKey: ['jobs', query, page], queryFn: () => api<JobPage>('/jobs', { params: { ...query, page } }), placeholderData: keepPreviousData })
  if (q.isPending) return <div className="space-y-5" aria-label="Loading jobs">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-44" />)}</div>
  if (q.error) return <Failed error={q.error} retry={() => q.refetch()} />
  if (!q.data.jobs.length) return <>{empty}</>
  const pages = Math.ceil(q.data.total / q.data.per_page)
  const go = (n: number) => { set({ page: String(n) }); window.scrollTo(0, 0) }
  return (
    <div className={q.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
      {q.data.jobs.map((j) => <JobCard key={j.id} job={j} />)}
      {pages > 1 && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between border-t pt-5">
          <Button variant="outline" disabled={page <= 1} onClick={() => go(page - 1)}>Previous</Button>
          <span className="text-muted tabular-nums">Page {page} of {num(pages)}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => go(page + 1)}>Next</Button>
        </nav>
      )}
    </div>
  )
}

export function FindJobsPage() {
  const { params, set, active } = useFilters()
  const prefs = usePreferences()
  const sources = useSources()
  const search = useSearch()
  const [filters, setFilters] = useState(false)
  const [adding, setAdding] = useState(false)
  const [q, setQ] = useState(params.get('q') ?? '')
  const [loc, setLoc] = useState(params.get('location') ?? '')
  const run = (e: FormEvent) => {
    e.preventDefault()
    set({ q, location: loc })
    search.start({ keywords: q, location: loc })
  }
  const get = (k: string) => params.get(k) ?? ''
  const query = {
    q: get('q'), title: get('title'), company: get('company'), location: get('location'), experience: get('experience'), salary: get('salary'), currency: get('salary') ? get('currency') || prefs.data?.salary_currency || 'INR' : null,
    skills: params.getAll('skills'), work_mode: params.getAll('work_mode'), min_match: get('min_match'), posted_within: get('posted_within'), source: params.getAll('source'),
    include_closed: params.has('include_closed'), hidden: params.has('hidden'), sort: get('sort') || 'match',
  }
  const count = useQuery({ queryKey: ['jobs', query, Number(params.get('page') ?? 1)], queryFn: () => api<JobPage>('/jobs', { params: { ...query, page: Number(params.get('page') ?? 1) } }) }).data?.total
  const live = sources.data?.filter((s) => s.enabled && s.state !== 'needs_setup' && s.access !== 'none') ?? []
  const panel = <FilterForm key={params.toString()} {...{ params, set }} />
  return (
    <>
      <PageHead title="Find jobs" action={<Button variant="outline" onClick={() => setAdding(true)}><Plus /> Add a job</Button>}>
        {sources.data && (live.length ? <>Searches {live.map((s) => s.name).join(', ')}. <Link className="text-violet underline" to="/settings?tab=sources">Manage sources</Link></> : <>No job source is on. <Link className="text-violet underline" to="/settings?tab=sources">Set up sources</Link></>)}
      </PageHead>
      <form onSubmit={run} className="grid gap-3 rounded-lg bg-wash p-4 sm:grid-cols-[1.4fr_1fr_auto] sm:items-end">
        <Field label="Job title or keywords"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={prefs.data?.job_titles[0] ?? 'Data analyst'} maxLength={200} /></Field>
        <Field label="City or country"><Input value={loc} onChange={(e) => setLoc(e.target.value)} placeholder={prefs.data?.cities[0] ?? 'Hyderabad'} maxLength={200} /></Field>
        <Button type="submit" busy={search.running}>{search.running ? 'Searching' : 'Search'}</Button>
      </form>
      <SearchProgress s={search.search} />
      <div className="mt-6 grid items-start gap-10 lg:grid-cols-[250px_1fr]">
        <aside className="hidden lg:block" aria-label="Filters">{panel}</aside>
        <section aria-label="Results">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <p aria-live="polite" className="font-medium">{count !== undefined ? plural(count, 'job') : ' '}</p>
            <div className="flex items-center gap-2">
              <Button variant="outline" className="lg:hidden" onClick={() => setFilters(true)}><SlidersHorizontal /> Filters{active ? ` (${active})` : ''}</Button>
              <Select aria-label="Sort by" value={query.sort} onChange={(e) => set({ sort: e.target.value })}><option value="match">Best match</option><option value="newest">Newest</option><option value="salary">Highest salary</option></Select>
            </div>
          </div>
          <JobList query={query} empty={
            <Empty icon={SearchX} title="No jobs match" action={active > 0 && <Button variant="outline" onClick={() => set(Object.fromEntries(FILTERS.map((k) => [k, null])))}>Clear filters</Button>}>
              Try fewer filters or a broader job title. You can also search other sites yourself and add a listing here to score it.
            </Empty>} />
          <OutsideSearch q={get('q') || prefs.data?.job_titles[0] || ''} l={get('location') || prefs.data?.cities[0] || ''} />
        </section>
      </div>
      <Dialog open={filters} onOpenChange={setFilters} title="Filters">{panel}<Button className="mt-6 w-full" onClick={() => setFilters(false)}>Show jobs</Button></Dialog>
      <AddJob open={adding} onOpenChange={setAdding} />
    </>
  )
}

function SearchProgress({ s }: { s: Search | null }) {
  if (!s) return null
  if (s.status === 'running') return <div role="status" className="mt-3"><Note>Asking each source for jobs. This can take up to a minute.</Note></div>
  return (
    <details className="mt-3 rounded-md border px-4 py-2.5">
      <summary>{s.jobs_found ? `${plural(s.jobs_found, 'job')} checked, ${num(s.jobs_new)} new` : 'Search finished'}{s.results.some((r) => r.status === 'error') && <span className="text-warn"> (some sources had problems)</span>}</summary>
      <ul className="mt-2 divide-y border-t text-sm">
        {s.results.map((r) => (
          <li key={r.source} className="flex flex-wrap justify-between gap-x-4 py-2"><span className="font-medium">{r.name}</span>
            <span className={r.status === 'error' ? 'text-bad' : 'text-muted'}>{r.status === 'ok' ? `${num(r.fetched)} found, ${num(r.new)} new, ${num(r.duplicates)} already known` : r.message}</span></li>
        ))}
      </ul>
    </details>
  )
}

function FilterForm({ params, set }: { params: URLSearchParams; set: ReturnType<typeof useFilters>['set'] }) {
  const meta = useMeta()
  const prefs = usePreferences()
  const text = (k: string, label: string, extra: object = {}) => (
    <Field label={label}>
      <Input defaultValue={params.get(k) ?? ''} onBlur={(e) => e.target.value !== (params.get(k) ?? '') && set({ [k]: e.target.value })} onKeyDown={(e) => e.key === 'Enter' && set({ [k]: e.currentTarget.value })} {...extra} />
    </Field>
  )
  return (
    <div className="space-y-5">
      <Field label="Match percentage"><Select value={params.get('min_match') ?? ''} onChange={(e) => set({ min_match: e.target.value })}><option value="">Any</option><option value="60">60% or more</option><option value="75">75% or more</option><option value="90">90% or more</option></Select></Field>
      <div><p className="mb-1.5 text-sm font-medium">Work mode</p><Choices<WorkMode> label="Work mode" options={[{ value: 'remote', label: 'Remote' }, { value: 'hybrid', label: 'Hybrid' }, { value: 'office', label: 'Office' }]} value={params.getAll('work_mode') as WorkMode[]} onChange={(v) => set({ work_mode: v })} /></div>
      <Field label="Date posted"><Select value={params.get('posted_within') ?? ''} onChange={(e) => set({ posted_within: e.target.value })}><option value="">Any time</option><option value="1">Last 24 hours</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></Select></Field>
      {text('title', 'Job title')}
      {text('company', 'Company')}
      {text('experience', 'Your experience in years', { type: 'number', min: 0, max: 60, step: 0.5 })}
      <Field label="Minimum yearly salary" hint="Shows only listings that state pay in this currency.">
        <div className="flex gap-2">
          <select aria-label="Currency" className="field h-10 w-20 px-2" value={params.get('currency') ?? prefs.data?.salary_currency ?? 'INR'} onChange={(e) => set({ currency: e.target.value })}>{CURRENCIES.map((c) => <option key={c}>{c}</option>)}</select>
          <Input type="number" min={0} step={10000} defaultValue={params.get('salary') ?? ''} onBlur={(e) => e.target.value !== (params.get('salary') ?? '') && set({ salary: e.target.value })} onKeyDown={(e) => e.key === 'Enter' && set({ salary: e.currentTarget.value })} />
        </div>
      </Field>
      <Field label="Skills"><TagInput value={params.getAll('skills')} onChange={(v) => set({ skills: v })} suggestions={meta.data?.skills.map((s) => s.name)} placeholder="Python" max={15} /></Field>
      <div className="space-y-2">
        <label className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-violet" checked={params.has('include_closed')} onChange={(e) => set({ include_closed: e.target.checked ? '1' : null })} /> Include closed jobs</label>
        <label className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-violet" checked={params.has('hidden')} onChange={(e) => set({ hidden: e.target.checked ? '1' : null })} /> Show only jobs I hid</label>
      </div>
      {FILTERS.some((k) => params.has(k)) && <Button variant="outline" size="sm" onClick={() => set(Object.fromEntries(FILTERS.map((k) => [k, null])))}>Clear filters</Button>}
    </div>
  )
}

function OutsideSearch({ q, l }: { q: string; l: string }) {
  const sources = useSources()
  const off = sources.data?.filter((s) => s.search_url) ?? []
  if (!off.length) return null
  return (
    <section className="mt-8 rounded-lg border px-5 py-4">
      <h2>Sites that are not connected</h2>
      <p className="mt-1 max-w-prose text-muted">These sites do not offer a public way for apps to search their jobs, so no results come from them. Search there yourself, then use “Add a job” to score a listing here.</p>
      <ul className="mt-3 flex flex-wrap gap-2">
        {off.map((s) => <li key={s.id}><Button asChild size="sm" variant="outline"><a target="_blank" rel="noopener noreferrer" href={s.search_url!.replace('{q}', encodeURIComponent(q)).replace('{l}', encodeURIComponent(l))}>Open {s.name}</a></Button></li>)}
      </ul>
    </section>
  )
}

function AddJob({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const nav = useNavigate()
  const refresh = useRefreshJobs()
  const add = useAction((body: Record<string, unknown>) => api<Job>('/jobs', { body }), {
    done: (j) => (j.already_added ? 'You already added this job' : 'Job added'),
    onDone: (j) => { onOpenChange(false); refresh(); nav(`/jobs/${j.id}`) },
  })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    add.mutate({ ...f, work_mode: f.work_mode || null })
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Add a job" description="Paste a listing from any site. Only you can see it.">
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Job title"><Input name="title" required minLength={2} maxLength={300} /></Field><Field label="Company"><Input name="company" required maxLength={200} /></Field></div>
        <Field label="Link to the listing"><Input name="url" type="url" placeholder="https://" /></Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Location"><Input name="location" maxLength={300} /></Field>
          <Field label="Work mode"><Select name="work_mode" defaultValue=""><option value="">Read from the description</option><option value="office">Office</option><option value="hybrid">Hybrid</option><option value="remote">Remote</option></Select></Field></div>
        <Field label="Salary, if stated"><Input name="salary_text" placeholder="12-18 LPA" maxLength={150} /></Field>
        <Field label="Job description" hint="Paste the full text. The score is based on it."><Textarea name="description" required minLength={30} className="min-h-40" /></Field>
        <Button type="submit" busy={add.isPending}>Add job</Button>
      </form>
    </Dialog>
  )
}

export function MatchesPage() {
  const { params, set } = useFilters()
  const d = useDashboard()
  const band = (params.get('band') ?? 'all') as Category | 'all'
  const range = band === 'all' ? { min_match: 60, max_match: 100 } : { min_match: CATEGORY[band].min || null, max_match: CATEGORY[band].max }
  const n = (k: Category) => (d.data ? <span className="ml-1.5 text-sm text-muted tabular-nums">{num(d.data.bands[k])}</span> : null)
  return (
    <>
      <PageHead title="AI job matches">Every discovered job, scored against your resume and preferences. <Link className="text-violet underline" to="/settings?tab=matching">Change what counts most</Link></PageHead>
      <Tabs value={band} onChange={(v) => set({ band: v === 'all' ? null : v })} tabs={[{ value: 'all', label: '60% and higher' }, ...(['excellent', 'strong', 'moderate', 'low'] as const).map((k) => ({ value: k, label: <>{CATEGORY[k].label}{n(k)}</> }))]} />
      <div className="mt-6">
        <JobList key={band} query={{ ...range, sort: 'match' }} empty={
          <Empty icon={Sparkles} title={band === 'all' ? 'No matches yet' : `No ${CATEGORY[band].label.toLowerCase()}es right now`} action={<><Button asChild><Link to="/jobs">Find jobs</Link></Button><Button asChild variant="outline"><Link to="/resume">Check my profile</Link></Button></>}>
            {d.data?.completeness.percent === 0 ? 'Upload your resume first, so jobs can be scored.' : 'New jobs are scored as soon as they are found. A fuller profile and more job sources both help.'}
          </Empty>} />
      </div>
    </>
  )
}

export function SavedPage() {
  return (
    <>
      <PageHead title="Saved jobs">Jobs you kept for later. Each one is also on your application tracker.</PageHead>
      <JobList query={{ saved: true, sort: 'match' }} empty={<Empty icon={Bookmark} title="No saved jobs" action={<Button asChild><Link to="/matches">See my matches</Link></Button>}>Select “Save job” on any listing to keep it here.</Empty>} />
    </>
  )
}

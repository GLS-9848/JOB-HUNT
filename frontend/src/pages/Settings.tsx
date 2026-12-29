import { CircleAlert, CircleCheck, CircleDashed, ExternalLink, Lock } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { MatchBar } from '@/components/match'
import { Button, Choices, Dialog, Failed, Field, Input, Note, PageHead, Panel, Select, Skeleton, Switch, TabPanel, Tabs, TagInput } from '@/components/ui'
import { api } from '@/lib/api'
import { ago, cn, hour, num } from '@/lib/format'
import { useAction, useAdmin, useMe, useMeta, usePreferences, useSources } from '@/lib/queries'
import type { AdminSettings, Meta, Preferences, Source, SourceResult, WorkMode } from '@/lib/types'

export default function SettingsPage() {
  const [params, setParams] = useSearchParams()
  const me = useMe()
  const prefs = usePreferences()
  const meta = useMeta()
  const admin = me.data?.role === 'admin'
  const tab = params.get('tab') ?? 'jobs'
  const tabs = [{ value: 'jobs', label: 'Job preferences' }, { value: 'matching', label: 'Matching' }, { value: 'notifications', label: 'Notifications' }, { value: 'sources', label: 'Job sources' },
    ...(admin ? [{ value: 'services', label: 'AI and email' }] : []), { value: 'privacy', label: 'Account and privacy' }]
  const ready = prefs.data && meta.data
  const wait = prefs.error ? <Failed error={prefs.error} retry={() => prefs.refetch()} /> : <Skeleton className="h-72" />
  const props = ready ? { p: prefs.data, meta: meta.data } : null
  return (
    <>
      <PageHead title="Settings" />
      <Tabs value={tab} onChange={(v) => setParams({ tab: v }, { replace: true })} tabs={tabs}>
        <div className="max-w-3xl pt-7">
          <TabPanel value="jobs">{props ? <JobPrefs key={JSON.stringify(props.p)} {...props} /> : wait}</TabPanel>
          <TabPanel value="matching">{props ? <Matching key={JSON.stringify(props.p.match_weights)} {...props} /> : wait}</TabPanel>
          <TabPanel value="notifications">{props ? <Notify key={JSON.stringify(props.p)} {...props} emailOn={!!me.data?.email_connected} /> : wait}</TabPanel>
          <TabPanel value="sources"><Sources admin={admin} /></TabPanel>
          {admin && <TabPanel value="services"><Services /></TabPanel>}
          <TabPanel value="privacy"><Privacy /></TabPanel>
        </div>
      </Tabs>
    </>
  )
}

const useSavePrefs = (done: string) => useAction((body: Preferences) => api('/preferences', { method: 'PUT', body }), { done, refresh: ['preferences', 'profile', 'dashboard', 'jobs', 'job', 'resumes'] })
type P = { p: Preferences; meta: Meta }

function JobPrefs({ p: initial, meta }: P) {
  const [p, setP] = useState(initial)
  const save = useSavePrefs('Preferences saved and jobs rescored')
  const set = (x: Partial<Preferences>) => setP((o) => ({ ...o, ...x }))
  const byName = new Map(meta.countries.map((c) => [c.name.toLowerCase(), c.code]))
  const [bad, setBad] = useState('')
  const zones = Intl.supportedValuesOf('timeZone')
  return (
    <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate(p) }}>
      <Field label="Job titles you want" hint="The daily search uses the first three. Press Enter after each one."><TagInput value={p.job_titles} onChange={(v) => set({ job_titles: v })} placeholder="Python Developer" max={10} /></Field>
      <div className="grid gap-6 sm:grid-cols-2">
        <Field label="Preferred cities"><TagInput value={p.cities} onChange={(v) => set({ cities: v })} suggestions={meta.cities} placeholder="Hyderabad" max={15} /></Field>
        <Field label="Preferred countries" hint={bad && <span className="text-bad">{bad}</span>}>
          <TagInput value={p.countries.map((c) => meta.countries.find((x) => x.code === c)?.name ?? c)} suggestions={meta.countries.map((c) => c.name)} placeholder="India" max={15}
            onChange={(v) => { const miss = v.find((n) => !byName.has(n.toLowerCase())); setBad(miss ? `“${miss}” is not on the list. Choose a suggested country.` : ''); set({ countries: v.flatMap((n) => byName.get(n.toLowerCase()) ?? []) }) }} />
        </Field>
      </div>
      <div><p className="mb-1.5 text-sm font-medium">Where you want to work</p><Choices<WorkMode> label="Where you want to work" options={[{ value: 'remote', label: 'Remote' }, { value: 'hybrid', label: 'Hybrid' }, { value: 'office', label: 'Office' }]} value={p.work_modes} onChange={(v) => set({ work_modes: v })} /></div>
      <div className="grid gap-6 sm:grid-cols-[1fr_120px]">
        <Field label="Expected yearly salary" hint={p.expected_salary && p.salary_currency === 'INR' ? `₹${+(p.expected_salary / 1e5).toFixed(2)} lakh a year` : undefined}><Input type="number" min={0} step={1000} value={p.expected_salary ?? ''} onChange={(e) => set({ expected_salary: e.target.value ? Number(e.target.value) : null })} /></Field>
        <Field label="Currency"><Select value={p.salary_currency} onChange={(e) => set({ salary_currency: e.target.value })}>{['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'CAD', 'AUD'].map((c) => <option key={c}>{c}</option>)}</Select></Field>
      </div>
      <Panel className="px-5 py-2">
        <Switch label="Search for new jobs every day" hint="Uses your job titles, cities and countries on every connected source." checked={p.daily_search_enabled} onCheckedChange={(v) => set({ daily_search_enabled: v })} />
        <div className="grid gap-4 border-t py-4 sm:grid-cols-2">
          <Field label="Time of day"><Select value={p.daily_search_hour} disabled={!p.daily_search_enabled} onChange={(e) => set({ daily_search_hour: Number(e.target.value) })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{hour(h)}</option>)}</Select></Field>
          <Field label="Time zone"><Select value={p.timezone} onChange={(e) => set({ timezone: e.target.value })}>{(zones.includes(p.timezone) ? zones : [p.timezone, ...zones]).map((z) => <option key={z}>{z}</option>)}</Select></Field>
        </div>
      </Panel>
      <Button type="submit" busy={save.isPending}>Save preferences</Button>
    </form>
  )
}

function Matching({ p, meta }: P) {
  const [w, setW] = useState(p.match_weights)
  const save = useSavePrefs('Weights saved and jobs rescored')
  const total = Object.values(w).reduce((a, b) => a + b, 0)
  const defaults = Object.fromEntries(meta.weights.map((x) => [x.key, x.default]))
  const bar = Object.fromEntries(meta.weights.map((x) => [x.key, { label: x.label, weight: w[x.key], score: 100, points: 0, reason: '' }]))
  return (
    <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate({ ...p, match_weights: w }) }}>
      <p className="max-w-prose">Each job gets a score from 0 to 100% for six things. Set how much each one counts. The numbers must add up to 100.</p>
      <MatchBar components={bar} tall />
      <ul className="divide-y border-y">
        {meta.weights.map((x) => (
          <li key={x.key} className="grid grid-cols-[1fr_auto] items-center gap-x-5 gap-y-1 py-3 sm:grid-cols-[230px_1fr_auto]">
            <label htmlFor={`w-${x.key}`} className="font-medium">{x.label}</label>
            <input id={`w-${x.key}`} type="range" min={0} max={100} value={w[x.key]} onChange={(e) => setW({ ...w, [x.key]: Number(e.target.value) })} className="order-3 col-span-2 h-8 w-full accent-violet sm:order-none sm:col-span-1" />
            <span className="w-12 text-right font-medium tabular-nums">{w[x.key]}%</span>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" busy={save.isPending} disabled={total !== 100}>Save weights</Button>
        <Button variant="outline" onClick={() => setW(defaults)}>Use the standard weights</Button>
        <span role="status" className={cn('tabular-nums', total === 100 ? 'text-good' : 'font-medium text-bad')}>{total === 100 ? 'Adds up to 100%' : `Adds up to ${total}%. ${total > 100 ? `Take away ${total - 100}` : `Add ${100 - total}`}.`}</span>
      </div>
    </form>
  )
}

function Notify({ p: initial, meta, emailOn }: P & { emailOn: boolean }) {
  const [p, setP] = useState(initial)
  const save = useSavePrefs('Notification settings saved')
  return (
    <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate(p) }}>
      {!emailOn && <Note tone="warn">Email is not set up on this server yet, so notifications appear only inside the app.</Note>}
      <Panel className="divide-y px-5 py-1">{meta.notification_types.map((t) => <Switch key={t.key} label={t.label} checked={p.notify[t.key]} onCheckedChange={(v) => setP({ ...p, notify: { ...p.notify, [t.key]: v } })} />)}</Panel>
      <div className="grid gap-6 sm:grid-cols-2">
        <Field label="Email me" hint="Interview reminders and last-day deadlines are always sent right away unless this is Never."><Select value={p.email_frequency} onChange={(e) => setP({ ...p, email_frequency: e.target.value as Preferences['email_frequency'] })}><option value="instant">As things happen</option><option value="daily">Once a day</option><option value="weekly">Once a week</option><option value="off">Never</option></Select></Field>
        <Field label="Remind me to follow up after" hint="Counted in days from the date you applied."><Input type="number" min={1} max={60} value={p.follow_up_days} onChange={(e) => setP({ ...p, follow_up_days: Number(e.target.value) })} /></Field>
      </div>
      <Button type="submit" busy={save.isPending}>Save notification settings</Button>
    </form>
  )
}

// ------------------------------------------------------------------ job sources
const STATE: Record<Source['state'], { label: string; cls: string; icon: typeof CircleCheck }> = {
  connected: { label: 'Connected', cls: 'text-good', icon: CircleCheck }, ready: { label: 'Ready, not used yet', cls: 'text-good', icon: CircleCheck }, error: { label: 'Problem', cls: 'text-bad', icon: CircleAlert },
  needs_setup: { label: 'Needs setup', cls: 'text-warn', icon: CircleDashed }, off: { label: 'Off', cls: 'text-muted', icon: CircleDashed }, unavailable: { label: 'Not connected', cls: 'text-muted', icon: Lock },
}

function Sources({ admin }: { admin: boolean }) {
  const q = useSources()
  const [edit, setEdit] = useState<string | null>(null)
  if (q.isPending) return <Skeleton className="h-96" />
  if (!q.data) return <Failed error={q.error} retry={() => q.refetch()} />
  const on = q.data.filter((s) => s.access !== 'none')
  const row = (s: Source) => {
    const st = STATE[s.state]
    return (
      <li key={s.id} className="py-4">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1 basis-72">
            <h3 className="flex flex-wrap items-center gap-x-3 text-[17px]">{s.name} <span className={cn('flex items-center gap-1.5 text-sm font-medium', st.cls)}><st.icon className="size-4" /> {st.label}</span></h3>
            <p className="mt-1 text-muted">{s.about}</p>
            {s.state === 'error' && <p className="mt-1 text-bad">{s.last_error}</p>}
            {s.access !== 'none' && (s.jobs > 0 || s.last_success_at) && <p className="mt-1 text-sm text-muted">{num(s.jobs)} listings stored{s.last_success_at && `, last fetched ${ago(s.last_success_at)}`}{s.daily_quota && s.quota_used > 0 && `, ${s.quota_used} of ${s.daily_quota} requests used today`}</p>}
          </div>
          {s.access !== 'none' && admin && <Button size="sm" variant={s.state === 'needs_setup' ? 'primary' : 'outline'} onClick={() => setEdit(s.id)}>{s.state === 'needs_setup' ? 'Set up' : 'Manage'}</Button>}
          {s.access === 'none' && <Button asChild size="sm" variant="ghost"><a href={s.homepage} target="_blank" rel="noopener noreferrer">Open site <ExternalLink /></a></Button>}
        </div>
      </li>
    )
  }
  const editing = q.data.find((s) => s.id === edit)
  return (
    <div className="space-y-10">
      <section><h2 className="text-xl">Sources you can connect</h2><p className="mt-1 text-muted">Official APIs and public feeds. {!admin && 'An administrator manages these.'}</p><ul className="mt-3 divide-y border-y">{on.map(row)}</ul></section>
      <section><h2 className="text-xl">Sources that do not allow it</h2><p className="mt-1 text-muted">This app does not copy pages from sites without permission, so no jobs come from these.</p><ul className="mt-3 divide-y border-y">{q.data.filter((s) => s.access === 'none').map(row)}</ul></section>
      <Dialog open={!!editing} onOpenChange={() => setEdit(null)} title={editing?.name} description={editing?.access === 'key' ? 'Keys are encrypted on the server and never shown again.' : undefined}>{editing && <SourceForm s={editing} onDone={() => setEdit(null)} />}</Dialog>
    </div>
  )
}

function SourceForm({ s, onDone }: { s: Source; onDone: () => void }) {
  const [on, setOn] = useState(s.enabled || s.state === 'needs_setup')
  const [boards, setBoards] = useState(s.boards ?? [])
  const [result, setResult] = useState<SourceResult | null>(null)
  const save = useAction(async (f: Record<string, string>) => {
    const pick = (keys?: { key: string }[]) => Object.fromEntries((keys ?? []).map(({ key }) => [key, f[key] ?? '']))
    const saved = await api<Source>(`/admin/sources/${s.id}`, { method: 'PUT', body: { enabled: on, credentials: pick(s.credentials), options: pick(s.options), boards: s.access === 'boards' ? boards : null } })
    return on && saved.state !== 'needs_setup' ? api<SourceResult>(`/admin/sources/${s.id}/test`, { method: 'POST' }) : null
  }, { refresh: ['sources', 'jobs', 'dashboard'], done: (r) => (r ? undefined : 'Source saved'), onDone: (r) => (r ? setResult(r) : onDone()) })
  const submit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); setResult(null); save.mutate(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>) }
  return (
    <form onSubmit={submit} className="space-y-4">
      {s.setup.length > 0 && <div><p className="font-medium">How to connect</p><ol className="mt-1 list-decimal space-y-1 pl-5">{s.setup.map((x) => <li key={x}>{x}</li>)}</ol></div>}
      {s.docs_url && <p><a className="inline-flex items-center gap-1.5 text-violet underline" href={s.docs_url} target="_blank" rel="noopener noreferrer">{s.access === 'key' ? `Get a key from ${s.name}` : `Read about ${s.name}'s feed`} <ExternalLink className="size-4" /></a></p>}
      {s.credentials?.map((c) => <Field key={c.key} label={c.label} hint={c.saved ? 'Saved. Leave empty to keep it.' : undefined}><Input name={c.key} type={c.secret ? 'password' : 'text'} autoComplete="off" required={!c.saved && on} placeholder={c.saved ? '••••••••' : ''} /></Field>)}
      {s.options?.map((o) => <Field key={o.key} label={o.label} hint={o.help}><Input name={o.key} defaultValue={o.value} /></Field>)}
      {s.boards && <Field label="Company boards" hint="Paste a careers page address or type the board name, then press Enter."><TagInput value={boards} onChange={setBoards} max={60} /></Field>}
      <Switch label="Use this source" checked={on} onCheckedChange={setOn} />
      {result && <Note tone={result.status === 'ok' ? 'good' : 'bad'}>{result.status === 'ok' ? `Working. ${num(result.fetched)} jobs received, ${num(result.new)} new.${result.message ? ` ${result.message}` : ''}` : result.message}</Note>}
      <div className="flex gap-2"><Button type="submit" busy={save.isPending}>{on ? 'Save and test' : 'Save'}</Button><Button variant="outline" onClick={onDone}>Close</Button></div>
    </form>
  )
}

// ------------------------------------------------------------------ AI and email
function Services() {
  const q = useAdmin(true)
  if (q.isPending) return <Skeleton className="h-96" />
  if (!q.data) return <Failed error={q.error} retry={() => q.refetch()} />
  return <div className="space-y-12"><AiForm key={JSON.stringify(q.data.ai)} s={q.data.ai} /><EmailForm key={JSON.stringify(q.data.email)} s={q.data.email} /></div>
}
const Row = ({ children }: { children: ReactNode }) => <div className="flex flex-wrap items-center gap-2">{children}</div>

function AiForm({ s }: { s: AdminSettings['ai'] }) {
  const [provider, setProvider] = useState(s.provider)
  const save = useAction((f: Record<string, string>) => api('/admin/settings/ai', { method: 'PUT', body: { ...f, provider, auto_analyse: Number(f.auto_analyse ?? 0) } }), { done: 'AI settings saved', refresh: ['admin', 'me'] })
  const test = useAction(() => api<{ message: string }>('/admin/settings/ai/test', { method: 'POST' }), { done: (r) => r.message })
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>) }}>
      <div><h2 className="text-xl">AI provider</h2><p className="mt-1 max-w-prose text-muted">Used for reading resumes, written match analysis and the career assistant. Match scores work without it. Your provider bills you for what is used.</p></div>
      <Field label="Provider"><Select value={provider} onChange={(e) => setProvider(e.target.value as typeof provider)}><option value="">None</option><option value="anthropic">Anthropic (Claude)</option><option value="openai_compatible">Any OpenAI-compatible service, including local models</option></Select></Field>
      {provider === 'openai_compatible' && <Field label="Address" hint="The part before /chat/completions. For Ollama on the same computer with Docker, use http://host.docker.internal:11434/v1"><Input name="base_url" type="url" required defaultValue={s.base_url} placeholder="https://api.example.com/v1" /></Field>}
      {provider && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="API key" hint={s.key_saved && provider === s.provider ? 'Saved. Leave empty to keep it.' : provider === 'anthropic' ? <>Create one at <a className="underline" href="https://platform.claude.com/" target="_blank" rel="noopener noreferrer">platform.claude.com</a></> : 'Leave empty if the service does not need one.'}><Input name="api_key" type="password" autoComplete="off" /></Field>
            <Field label="Model" hint={provider === 'anthropic' ? `Leave empty for ${s.default_model}. Claude Haiku 5.5 (claude-haiku-5-5) costs much less.` : undefined}><Input name="model" key={provider} defaultValue={provider === s.provider ? s.model : ''} required={provider === 'openai_compatible'} /></Field>
          </div>
          <Field label="Matches to analyse automatically each day" hint="For each person who allows AI. Every analysis is one paid request. Use 0 to analyse only when asked."><Input name="auto_analyse" type="number" min={0} max={50} defaultValue={s.auto_analyse} className="max-w-28" /></Field>
        </>
      )}
      <Row><Button type="submit" busy={save.isPending}>Save AI settings</Button>{s.provider && <Button variant="outline" busy={test.isPending} onClick={() => test.mutate()}>Test connection</Button>}</Row>
    </form>
  )
}

function EmailForm({ s }: { s: AdminSettings['email'] }) {
  const save = useAction((f: Record<string, string>) => api('/admin/settings/email', { method: 'PUT', body: { ...f, port: Number(f.port) } }), { done: 'Email settings saved', refresh: ['admin', 'me'] })
  const test = useAction(() => api<{ message: string }>('/admin/settings/email/test', { method: 'POST' }), { done: (r) => r.message })
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>) }}>
      <div><h2 className="text-xl">Email</h2><p className="mt-1 max-w-prose text-muted">Any mail server works. For Gmail, use smtp.gmail.com, port 587, and an <a className="underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer">app password</a>. Clear the server name to turn email off.</p></div>
      <div className="grid gap-4 sm:grid-cols-[1fr_110px_150px]"><Field label="Server name"><Input name="host" defaultValue={s.host} placeholder="smtp.gmail.com" /></Field><Field label="Port"><Input name="port" type="number" min={1} max={65535} required defaultValue={s.port} /></Field>
        <Field label="Security"><Select name="security" defaultValue={s.security}><option value="starttls">STARTTLS</option><option value="ssl">SSL/TLS</option><option value="none">None</option></Select></Field></div>
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Username"><Input name="username" autoComplete="off" defaultValue={s.username} /></Field><Field label="Password" hint={s.password_saved ? 'Saved. Leave empty to keep it.' : undefined}><Input name="password" type="password" autoComplete="new-password" /></Field></div>
      <Field label="Send from"><Input name="from_address" type="email" defaultValue={s.from_address} /></Field>
      <Row><Button type="submit" busy={save.isPending}>Save email settings</Button>{s.host && <Button variant="outline" busy={test.isPending} onClick={() => test.mutate()}>Send me a test email</Button>}</Row>
    </form>
  )
}

// ------------------------------------------------------------------ account
function Privacy() {
  const me = useMe()
  const [open, setOpen] = useState(false)
  const consent = useAction((allow: boolean) => api('/account/ai-consent', { method: 'PUT', body: { allow } }), { done: (_, v) => (v ? 'AI processing is on' : 'AI processing is off'), refresh: ['me'] })
  const change = useAction((b: object) => api('/account/password', { body: b }), { done: 'Password changed. Other devices were signed out.' })
  const del = useAction((password: string) => api('/account/delete', { body: { password } }), { onDone: () => location.assign('/register') })
  return (
    <div className="space-y-12">
      <section>
        <h2 className="text-xl">AI processing</h2>
        <Panel className="mt-3 px-5 py-2"><Switch label="Allow my resume and profile to be sent to the AI provider" checked={me.data?.ai_consent ?? false} disabled={consent.isPending} onCheckedChange={(v) => consent.mutate(v)}
          hint="Includes your name, contact details and work history. Used only when you upload a resume, ask the assistant or request an analysis, and for daily analysis if the administrator turned that on. The provider's own data policy applies." /></Panel>
        <p className="mt-2 text-sm text-muted">Your resume is never sent to job sources. They receive only search words and places.</p>
      </section>
      <section>
        <h2 className="text-xl">Password</h2>
        <form className="mt-3 max-w-sm space-y-4" onSubmit={(e) => { e.preventDefault(); const f = e.currentTarget; change.mutate(Object.fromEntries(new FormData(f)), { onSuccess: () => f.reset() }) }}>
          <input type="text" name="username" autoComplete="username" value={me.data?.email ?? ''} readOnly hidden />
          <Field label="Current password"><Input name="current" type="password" autoComplete="current-password" required /></Field>
          <Field label="New password" hint="At least 10 characters, with a letter and a number or symbol."><Input name="password" type="password" autoComplete="new-password" required minLength={10} /></Field>
          <Button type="submit" variant="outline" busy={change.isPending}>Change password</Button>
        </form>
      </section>
      <section><h2 className="text-xl">Your data</h2><p className="mt-1 mb-3 text-muted">Download everything stored about you as a JSON file.</p><Button asChild variant="outline"><a href="/api/account/export">Download my data</a></Button></section>
      <section>
        <h2 className="text-xl">Delete account</h2><p className="mt-1 mb-3 text-muted">Removes your profile, resumes, applications and history for good.</p><Button variant="danger" onClick={() => setOpen(true)}>Delete my account</Button>
        <Dialog open={open} onOpenChange={setOpen} title="Delete your account?" description="This cannot be undone.">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); del.mutate(String(new FormData(e.currentTarget).get('password'))) }}>
            <Field label="Enter your password to confirm"><Input name="password" type="password" autoComplete="current-password" required /></Field>
            <Row><Button type="submit" variant="danger" busy={del.isPending}>Delete my account</Button><Button variant="outline" onClick={() => setOpen(false)}>Keep it</Button></Row>
          </form>
        </Dialog>
      </section>
    </div>
  )
}

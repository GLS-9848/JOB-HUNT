import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Eraser, SendHorizontal, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import Markdown from 'react-markdown'
import { Link, useSearchParams } from 'react-router-dom'
import remarkGfm from 'remark-gfm'
import { toast } from 'sonner'
import { Button, Failed, Field, Note, PageHead, Select, Skeleton } from '@/components/ui'
import { api, ApiError, message } from '@/lib/api'
import { cn } from '@/lib/format'
import { useAction, useBoard, useMe } from '@/lib/queries'
import type { ChatMessage, Job, JobPage } from '@/lib/types'

type Thread = { messages: ChatMessage[]; actions: { key: string; label: string; needs_job: boolean }[] }

export default function AssistantPage() {
  const [params, setParams] = useSearchParams()
  const job = params.get('job')
  const me = useMe()
  const qc = useQueryClient()
  const board = useBoard()
  const matches = useQuery({ queryKey: ['jobs', 'assistant'], queryFn: () => api<JobPage>('/jobs', { params: { min_match: 60, per_page: 30 } }) })
  const current = useQuery({ queryKey: ['job', job], queryFn: () => api<Job>(`/jobs/${job}`), enabled: !!job })
  const key = ['assistant', job]
  const thread = useQuery({ queryKey: key, queryFn: () => api<Thread>('/assistant', { params: { job_id: job } }) })
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const started = useRef(false)
  const clear = useAction(() => api('/assistant', { method: 'DELETE', params: { job_id: job } }), { done: 'Conversation cleared', refresh: ['assistant'] })
  const ai = !!(me.data?.ai_connected && me.data.ai_consent)

  const ask = async (label: string, body: { action?: string; message?: string }) => {
    setWaiting(label)
    setError(null)
    try {
      await api('/assistant', { body: { ...body, job_id: job } })
      await qc.invalidateQueries({ queryKey: key })
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(message(e), 0))
      if (body.message) setText(body.message)
    } finally {
      setWaiting(null)
    }
  }
  useEffect(() => { if (thread.data?.messages.length || waiting) end.current?.scrollIntoView({ block: 'nearest' }) }, [thread.data?.messages.length, waiting])
  useEffect(() => {
    const action = params.get('action')
    const found = thread.data?.actions.find((a) => a.key === action)
    if (!found || started.current) return
    started.current = true // run a linked action once
    setParams((p) => { p.delete('action'); return p }, { replace: true })
    ask(found.label, { action: found.key })
  }, [thread.data])

  const send = () => {
    const m = text.trim()
    if (!m || waiting) return
    setText('')
    ask(m, { message: m })
  }
  const onKey = (e: KeyboardEvent) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }
  const options = new Map<string, string>()
  if (current.data) options.set(current.data.id, `${current.data.title}, ${current.data.company}`)
  board.data?.applications.forEach((a) => a.job_id && options.set(a.job_id, `${a.title}, ${a.company}`))
  matches.data?.jobs.forEach((j) => options.set(j.id, `${j.title}, ${j.company}`))
  const msgs = thread.data?.messages ?? []
  return (
    <>
      <PageHead title="Career assistant" action={msgs.length > 0 && <Button variant="ghost" busy={clear.isPending} onClick={() => clear.mutate()}><Eraser /> Clear conversation</Button>}>Answers come from your profile and the job you choose. It will not claim skills or experience you do not have.</PageHead>
      {me.data && !ai && (
        <Note className="mb-5">
          {!me.data.ai_connected ? <>No AI provider is connected yet, so only the first few actions work, using the app's own analysis. {me.data.role === 'admin' ? <Link className="underline" to="/settings?tab=services">Connect a provider</Link> : 'An administrator can connect one in Settings.'}</> : <>AI processing is off for your account. <Link className="underline" to="/settings?tab=privacy">Review and turn it on</Link> to get full answers.</>}
        </Note>
      )}
      <div className="grid items-start gap-8 lg:grid-cols-[280px_1fr]">
        <div className="space-y-5 lg:sticky lg:top-8">
          <Field label="Job to talk about"><Select value={job ?? ''} onChange={(e) => setParams(e.target.value ? { job: e.target.value } : {})}><option value="">No specific job</option>{[...options].map(([id, name]) => <option key={id} value={id}>{name}</option>)}</Select></Field>
          <div>
            <p className="mb-2 text-sm font-medium">Ask for</p>
            <ul className="flex flex-wrap gap-2 lg:flex-col lg:gap-1">
              {thread.data?.actions.map((a) => (
                <li key={a.key}><button type="button" disabled={!!waiting || (a.needs_job && !job)} onClick={() => ask(a.label, { action: a.key })} className="w-full rounded-md border px-3 py-1.5 text-left hover:border-violet hover:bg-violet-soft disabled:border-line disabled:bg-white disabled:text-[#8a92b2] lg:py-2">{a.label}</button></li>
              ))}
            </ul>
            {!job && <p className="mt-2 text-sm text-muted">Choose a job to use the actions that need one.</p>}
          </div>
        </div>
        <section aria-label="Conversation" className="flex min-h-[60dvh] min-w-0 flex-col rounded-lg border">
          <div className="flex-1 space-y-6 p-4 sm:p-6" aria-live="polite">
            {thread.isPending ? <Skeleton className="h-32" /> : thread.error ? <Failed error={thread.error} retry={() => thread.refetch()} /> : !msgs.length && !waiting && (
              <div className="max-w-prose py-6 text-muted"><p className="text-lg font-medium text-ink">{current.data ? `Ask about ${current.data.title} at ${current.data.company}` : 'What would you like help with?'}</p><p className="mt-1">{job ? 'Compare it with your resume, prepare for the interview, or write a cover letter.' : 'Choose a job for tailored help, or ask a general career question.'}</p></div>
            )}
            {msgs.map((m) => <Message key={m.id} m={m} />)}
            {waiting && <><p className="ml-auto w-fit max-w-[85%] rounded-lg bg-navy-soft px-4 py-2.5 whitespace-pre-line">{waiting}</p><p role="status" className="animate-pulse text-muted">Working on it. Longer answers can take a minute.</p></>}
            {error && <Note tone={error.status === 409 ? 'warn' : 'bad'}>{error.message}{error.code === 'no_profile' && <> <Link className="underline" to="/resume">Open my profile</Link></>}</Note>}
            <div ref={end} />
          </div>
          <div className="flex items-end gap-2 border-t p-3">
            <textarea aria-label="Your question" rows={1} value={text} maxLength={6000} onChange={(e) => setText(e.target.value)} onKeyDown={onKey} disabled={!ai} placeholder={ai ? 'Ask a question' : 'Connect AI to ask your own questions'} className="field field-sizing-content max-h-48 min-h-10 flex-1 resize-none" />
            <Button aria-label="Send" disabled={!text.trim() || !!waiting || !ai} onClick={send}><SendHorizontal /></Button>
          </div>
        </section>
      </div>
    </>
  )
}

function Message({ m }: { m: ChatMessage }) {
  if (m.role === 'user') return <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-navy-soft px-4 py-2.5 whitespace-pre-line">{m.content}</p>
  const copy = () => navigator.clipboard.writeText(m.content).then(() => toast.success('Copied'), () => toast.error('Could not copy. Select the text instead.'))
  return (
    <div className="max-w-[72ch] min-w-0">
      <div className="prose-chat break-words"><Markdown remarkPlugins={[remarkGfm]} components={{ a: (p) => <a {...p} target="_blank" rel="noopener noreferrer" />, img: () => null }}>{m.content}</Markdown></div>
      {m.warnings.map((w) => <Note key={w} tone="warn" className={cn('mt-3 flex gap-2.5')}><TriangleAlert className="mt-0.5 size-4 shrink-0" /> {w}</Note>)}
      <Button size="sm" variant="ghost" className="mt-2 -ml-3" onClick={copy}><Copy /> Copy</Button>
    </div>
  )
}

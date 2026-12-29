import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Brand } from '@/components/Shell'
import { Button, Field, Input, Note } from '@/components/ui'
import { MatchBar } from '@/components/match'
import { api, message } from '@/lib/api'
import { useMe } from '@/lib/queries'
import type { Me } from '@/lib/types'

type Mode = 'login' | 'register' | 'forgot' | 'reset'
const TEXT: Record<Mode, { title: string; intro: string; button: string }> = {
  login: { title: 'Sign in', intro: 'Pick up your job search where you left it.', button: 'Sign in' },
  register: { title: 'Create your account', intro: 'Then upload your resume to see how well each job fits you.', button: 'Create account' },
  forgot: { title: 'Reset your password', intro: 'Enter your email address and we will send you a link.', button: 'Send reset link' },
  reset: { title: 'Choose a new password', intro: 'You will be signed out on all your devices.', button: 'Save new password' },
}
const part = (label: string, weight: number, score: number) => ({ label, weight, score, points: 0, reason: '' })
const MODEL = { skills: part('Technical skills', 35, 90), experience: part('Experience', 25, 100), role: part('Job role', 15, 80), education: part('Education', 10, 100), location: part('Location', 10, 60), industry: part('Industry', 5, 100) }

export function AuthPage({ mode }: { mode: Mode }) {
  const t = TEXT[mode]
  const me = useMe()
  const qc = useQueryClient()
  const nav = useNavigate()
  const loc = useLocation()
  const [params] = useSearchParams()
  const [error, setError] = useState('')
  const [sent, setSent] = useState('')
  const [busy, setBusy] = useState(false)
  const options = useQuery({ queryKey: ['options'], queryFn: () => api<{ allow_registration: boolean; password_reset: boolean }>('/auth/options') })
  useEffect(() => { setError(''); setSent('') }, [mode])
  if (me.data && (mode === 'login' || mode === 'register')) return <Navigate to={(loc.state as { from?: string } | null)?.from ?? (mode === 'register' ? '/resume' : '/')} replace />

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true)
    setError('')
    try {
      if (mode === 'forgot') setSent((await api<{ message: string }>('/auth/forgot', { body: { email: f.email } })).message)
      else if (mode === 'reset') {
        await api('/auth/reset', { body: { token: params.get('token') ?? '', password: f.password } })
        qc.setQueryData(['me'], null)
        nav('/login', { state: { notice: 'Your password was changed. Sign in with the new one.' } })
      } else {
        const user = await api<Me>(`/auth/${mode}`, { body: mode === 'register' ? { ...f, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } : f })
        qc.clear()
        qc.setQueryData(['me'], user)
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }
  const notice = (loc.state as { notice?: string } | null)?.notice
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.05fr]">
      <main className="flex flex-col px-5 py-6 sm:px-12">
        <Brand className="text-ink" />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          <h1 className="text-3xl">{t.title}</h1>
          <p className="mt-2 text-muted">{t.intro}</p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            {notice && mode === 'login' && <Note tone="good">{notice}</Note>}
            {error && <div role="alert"><Note tone="bad">{error}</Note></div>}
            {sent ? <Note tone="good">{sent}</Note> : (
              <>
                {mode === 'register' && <Field label="Full name"><Input name="full_name" autoComplete="name" required maxLength={200} /></Field>}
                {mode !== 'reset' && <Field label="Email"><Input name="email" type="email" autoComplete="email" required /></Field>}
                {mode !== 'forgot' && (
                  <Field label={mode === 'reset' ? 'New password' : 'Password'} hint={mode === 'login' ? undefined : 'At least 10 characters, with a letter and a number or symbol.'}>
                    <Input name="password" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} required minLength={mode === 'login' ? 1 : 10} />
                  </Field>
                )}
                <Button type="submit" busy={busy} className="w-full" disabled={mode === 'register' && options.data?.allow_registration === false}>{t.button}</Button>
              </>
            )}
          </form>
          <div className="mt-6 space-y-2 text-muted">
            {mode === 'login' && options.data?.allow_registration !== false && <p>New here? <Link className="text-violet underline" to="/register">Create an account</Link></p>}
            {mode === 'login' && <p><Link className="text-violet underline" to="/forgot">Forgot your password?</Link></p>}
            {mode !== 'login' && <p>Have an account? <Link className="text-violet underline" to="/login">Sign in</Link></p>}
          </div>
        </div>
      </main>
      <aside className="hidden flex-col justify-center bg-ink px-14 text-white lg:flex xl:px-20">
        <p className="max-w-md text-3xl leading-tight font-semibold tracking-tight text-balance">See why a job fits you before you spend an evening applying.</p>
        <div className="mt-10 max-w-lg rounded-lg bg-white p-6 text-ink">
          <p className="font-medium">How the match score is built</p>
          <MatchBar components={MODEL} tall className="mt-4" />
          <ul className="mt-5 grid grid-cols-2 gap-x-8 gap-y-2">
            {Object.values(MODEL).map((m) => <li key={m.label} className="flex justify-between gap-3 border-b py-1.5"><span>{m.label}</span><span className="font-medium tabular-nums">{m.weight}%</span></li>)}
          </ul>
          <p className="mt-4 text-sm text-muted">You can change these weights at any time.</p>
        </div>
      </aside>
    </div>
  )
}

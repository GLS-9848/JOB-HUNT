import { useQueryClient } from '@tanstack/react-query'
import { Bell, Bookmark, FileText, KanbanSquare, LayoutDashboard, LogOut, Menu, MessageSquareText, Mic, Search, Settings, Sparkles, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router-dom'
import { api, ApiError } from '@/lib/api'
import { cn } from '@/lib/format'
import { useMe } from '@/lib/queries'
import { Failed, Skeleton } from './ui'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/jobs', label: 'Find Jobs', icon: Search },
  { to: '/matches', label: 'AI Job Matches', icon: Sparkles },
  { to: '/resume', label: 'My Resume', icon: FileText },
  { to: '/saved', label: 'Saved Jobs', icon: Bookmark },
  { to: '/applications', label: 'My Applications', icon: KanbanSquare },
  { to: '/interviews', label: 'Interview Preparation', icon: Mic },
  { to: '/assistant', label: 'Career Assistant', icon: MessageSquareText },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export const Brand = ({ className }: { className?: string }) => (
  <span className={cn('flex items-center gap-2.5 text-lg font-bold tracking-tight', className)}><img src="/icon.svg" alt="" className="size-7 rounded-md ring-1 ring-white/20" /> JOB HUNT</span>
)

export function Shell() {
  const me = useMe()
  const qc = useQueryClient()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const main = useRef<HTMLElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    setOpen(false)
    window.scrollTo(0, 0)
  }, [pathname])
  useEffect(() => {
    if (!open) return
    const close = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false)
        opener.current?.focus()
      }
    }
    addEventListener('keydown', close)
    return () => removeEventListener('keydown', close)
  }, [open])

  if (me.isPending) return <div className="p-8"><Skeleton className="h-9 w-56" /></div>
  if (me.error instanceof ApiError && me.error.status === 401 || me.data === null) return <Navigate to="/login" replace state={{ from: pathname }} />
  if (!me.data) return <div className="p-8"><Failed error={me.error} retry={() => me.refetch()} /></div>

  const logout = async () => {
    await api('/auth/logout', { method: 'POST' }).catch(() => undefined)
    qc.clear()
    location.assign('/login')
  }
  const nav = (
    <>
      <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => cn('flex h-10 items-center gap-3 rounded-md px-3 transition-colors focus-visible:outline-white', isActive ? 'bg-white/14 font-medium text-white' : 'text-[#c3caea] hover:bg-white/8 hover:text-white')}>
            <Icon className="size-[18px] shrink-0" /> {label}
            {to === '/notifications' && me.data.unread > 0 && <span className="ml-auto rounded-full bg-[#8a78ea] px-2 text-sm font-medium text-ink tabular-nums" aria-label={`${me.data.unread} unread`}>{me.data.unread > 99 ? '99+' : me.data.unread}</span>}
          </NavLink>
        ))}
      </nav>
      <div className="flex items-center gap-2 border-t border-white/12 px-4 py-3">
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-white">{me.data.full_name || 'Your account'}</p>
          <p className="truncate text-sm text-[#c3caea]">{me.data.email}</p>
        </div>
        <button type="button" onClick={logout} aria-label="Sign out" title="Sign out" className="rounded-md p-2 text-[#c3caea] hover:bg-white/10 hover:text-white focus-visible:outline-white"><LogOut className="size-[18px]" /></button>
      </div>
    </>
  )
  return (
    <div className="lg:pl-60">
      <a href="#main" className="sr-only z-50 rounded bg-white p-3 focus:not-sr-only focus:fixed focus:top-2 focus:left-2" onClick={(e) => { e.preventDefault(); main.current?.focus() }}>Skip to content</a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col bg-ink lg:flex">
        <Brand className="px-5 py-5 text-white" />
        {nav}
      </aside>
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between bg-ink px-4 text-white lg:hidden">
        <Brand />
        <button ref={opener} type="button" aria-expanded={open} aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)} className="relative -mr-1 rounded-md p-2 focus-visible:outline-white">
          {open ? <X className="size-6" /> : <Menu className="size-6" />}
          {!open && me.data.unread > 0 && <span className="absolute top-1.5 right-1.5 size-2.5 rounded-full bg-[#a99bf0] ring-2 ring-ink" />}
        </button>
      </header>
      {open && <div className="fixed inset-x-0 top-14 bottom-0 z-30 flex flex-col bg-ink lg:hidden">{nav}</div>}
      <main id="main" ref={main} tabIndex={-1} className="mx-auto max-w-[1240px] px-4 py-6 outline-none sm:px-8 sm:py-9"><Outlet /></main>
    </div>
  )
}

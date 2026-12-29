import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { api, message } from '@/lib/api'
import { plural } from '@/lib/format'
import { useRefreshJobs } from '@/lib/queries'
import type { Search } from '@/lib/types'

/** Starts a live search and follows it until every source has answered. */
export function useSearch(onDone?: (s: Search) => void) {
  const [search, setSearch] = useState<Search | null>(null)
  const refresh = useRefreshJobs()
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])
  const start = async (body: { keywords?: string; location?: string }) => {
    try {
      let s = await api<Search>('/search', { body })
      setSearch(s)
      const began = Date.now()
      while (s.status === 'running' && alive.current && Date.now() - began < 180_000) {
        await new Promise((r) => setTimeout(r, 1200))
        s = await api<Search>(`/search/${s.id}`)
      }
      if (!alive.current) return
      setSearch(s)
      await refresh()
      if (s.status === 'done') toast.success(s.jobs_new ? `Found ${plural(s.jobs_new, 'new job')}` : 'No new jobs this time')
      else toast.error(s.results.find((r) => r.message)?.message ?? 'The search did not finish. Try again.')
      onDone?.(s)
    } catch (e) {
      setSearch(null)
      toast.error(message(e))
    }
  }
  return { search, start, running: search?.status === 'running' }
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api, message } from './api'
import type { AdminSettings, Board, Dashboard, Job, Me, Meta, Preferences, Profile, Resume, Search, Source } from './types'

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: () => api<Me>('/auth/me'), retry: false, staleTime: 60_000, refetchInterval: 120_000 })
export const useMeta = () => useQuery({ queryKey: ['meta'], queryFn: () => api<Meta>('/meta'), staleTime: Infinity })
export const useProfile = () => useQuery({ queryKey: ['profile'], queryFn: () => api<Profile>('/profile') })
export const usePreferences = () => useQuery({ queryKey: ['preferences'], queryFn: () => api<Preferences>('/preferences') })
export const useResumes = () => useQuery({ queryKey: ['resumes'], queryFn: () => api<Resume[]>('/resumes') })
export const useDashboard = () => useQuery({ queryKey: ['dashboard'], queryFn: () => api<Dashboard>('/dashboard') })
export const useSources = () => useQuery({ queryKey: ['sources'], queryFn: () => api<Source[]>('/sources') })
export const useBoard = () => useQuery({ queryKey: ['applications'], queryFn: () => api<Board>('/applications') })
export const useAdmin = (on: boolean) => useQuery({ queryKey: ['admin'], queryFn: () => api<AdminSettings>('/admin/settings'), enabled: on })
export const useHistory = () =>
  useQuery({ queryKey: ['history'], queryFn: () => api<Search[]>('/search/history'), refetchInterval: (q) => (q.state.data?.some((h) => h.status === 'running') ? 1500 : false) })

/** Everything that shows jobs, scores or counts. */
const JOB_KEYS = ['jobs', 'job', 'dashboard', 'applications', 'history', 'sources', 'resumes', 'interviews']
export function useRefreshJobs() {
  const qc = useQueryClient()
  return () => Promise.all(JOB_KEYS.map((k) => qc.invalidateQueries({ queryKey: [k] })))
}

/** A change that refreshes the given data and reports the outcome. */
export function useAction<V = void, R = unknown>(fn: (v: V) => Promise<R>, opts: { done?: string | ((r: R, v: V) => string | undefined); refresh?: string[]; onDone?: (r: R, v: V) => void } = {}) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: async (r, v) => {
      const text = typeof opts.done === 'function' ? opts.done(r, v) : opts.done
      if (text) toast.success(text)
      opts.onDone?.(r, v)
      await Promise.all((opts.refresh ?? []).map((k) => qc.invalidateQueries({ queryKey: [k] })))
    },
    onError: (e) => toast.error(message(e)),
  })
}

export function useSaveJob() {
  return useAction((j: Job) => api(`/jobs/${j.id}/save`, { method: j.saved ? 'DELETE' : 'PUT' }), {
    done: (_, j) => (j.saved ? 'Removed from saved jobs' : 'Job saved'),
    refresh: ['jobs', 'job', 'dashboard', 'applications'],
  })
}
export function useHideJob() {
  return useAction((v: { id: string; hidden: boolean }) => api(`/jobs/${v.id}/hidden`, { method: 'PUT', body: { hidden: v.hidden } }), {
    done: (_, v) => (v.hidden ? 'Job hidden' : 'Job shown again'),
    refresh: ['jobs', 'job', 'dashboard'],
  })
}

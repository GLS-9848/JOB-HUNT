import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'
import type { Category, Job } from './types'

export const cn = (...a: ClassValue[]) => twMerge(clsx(a))
export const num = (n: number) => n.toLocaleString('en-IN')
export const plural = (n: number, one: string, many = one + 's') => `${num(n)} ${n === 1 ? one : many}`

const DAY = 86_400_000
export function ago(iso: string | null): string {
  if (!iso) return ''
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((start(new Date()) - start(new Date(iso))) / DAY)
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 30) return `${days} days ago`
  return date(iso)
}
export const date = (iso: string) =>
  new Date(iso.length === 10 ? iso + 'T00:00' : iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const dateTime = (iso: string) => new Date(iso).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
export const time = (iso: string) => new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
export const hour = (h: number) => `${h % 12 || 12} ${h < 12 ? 'AM' : 'PM'}`
export const fileSize = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1000))} KB`)

function money(n: number, cur: string): string {
  if (cur === 'INR') return n >= 1e7 ? `₹${+(n / 1e7).toFixed(2)} Cr` : `₹${+(n / 1e5).toFixed(1)} L`
  return new Intl.NumberFormat('en', { style: 'currency', currency: cur, notation: 'compact', maximumFractionDigits: 1 }).format(n)
}
export function salary(j: Pick<Job, 'salary_min' | 'salary_max' | 'salary_currency' | 'salary_text' | 'salary_estimated'>): string | null {
  const { salary_min: a, salary_max: b, salary_currency: c } = j
  if (!c || !(a || b)) return j.salary_text || null
  try {
    const range = a && b && a !== b ? `${money(a, c)} to ${money(b, c)}` : money((a || b)!, c)
    return `${range} a year${j.salary_estimated ? ' (estimate)' : ''}`
  } catch {
    return j.salary_text
  }
}
export function experience(j: Pick<Job, 'exp_min' | 'exp_max' | 'exp_inferred'>): string | null {
  if (j.exp_min === null && j.exp_max === null) return null
  const s = j.exp_max !== null ? `${j.exp_min ?? 0} to ${j.exp_max} years` : `${j.exp_min}+ years`
  return j.exp_inferred ? `About ${s}` : s
}
export const MODES = { remote: 'Remote', hybrid: 'Hybrid', office: 'Office' } as const
export const CATEGORY: Record<Category, { label: string; range: string; min: number; max: number; chip: string; bar: string }> = {
  excellent: { label: 'Excellent match', range: '90 to 100%', min: 90, max: 100, chip: 'bg-navy text-white', bar: 'bg-navy' },
  strong: { label: 'Strong match', range: '75 to 89%', min: 75, max: 89, chip: 'bg-violet text-white', bar: 'bg-violet' },
  moderate: { label: 'Moderate match', range: '60 to 74%', min: 60, max: 74, chip: 'bg-violet-soft text-[#4a39a8]', bar: 'bg-[#a99bf0]' },
  low: { label: 'Low match', range: 'Below 60%', min: 0, max: 59, chip: 'bg-wash text-muted ring-1 ring-inset ring-line', bar: 'bg-[#c3c9de]' },
}

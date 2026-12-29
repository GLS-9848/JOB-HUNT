import type { Component, Match } from '@/lib/types'
import { CATEGORY, cn } from '@/lib/format'

const ORDER = ['skills', 'experience', 'role', 'education', 'location', 'industry']

/** One bar split by weight: a wide segment matters more, and its fill shows how well you did there. */
export function MatchBar({ components, className, tall }: { components: Record<string, Component>; className?: string; tall?: boolean }) {
  const parts = ORDER.map((k) => components[k]).filter((c) => c && c.weight > 0)
  return (
    <div className={cn('flex gap-0.5', className)} role="img" aria-label={parts.map((c) => `${c.label} ${c.score}%`).join(', ')}>
      {parts.map((c) => (
        <div key={c.label} title={`${c.label}: ${c.score}%`} style={{ flexGrow: c.weight, flexBasis: 0 }} className={cn('overflow-hidden rounded-sm bg-[#e4e7f3]', tall ? 'h-4' : 'h-2')}>
          <div className={cn('h-full rounded-sm', c.score >= 75 ? 'bg-navy' : c.score >= 50 ? 'bg-violet' : 'bg-[#a99bf0]')} style={{ width: `${c.score}%` }} />
        </div>
      ))}
    </div>
  )
}

export function MatchChip({ match, className }: { match: Match; className?: string }) {
  const c = CATEGORY[match.category]
  return (
    <span className={cn('inline-flex items-baseline gap-1.5 rounded-md px-2.5 py-1 text-sm font-medium', c.chip, className)}>
      <span className="text-base font-semibold tabular-nums">{match.score}%</span> {c.label}
    </span>
  )
}

export function MatchBreakdown({ components }: { components: Record<string, Component> }) {
  return (
    <ul className="divide-y">
      {ORDER.map((k) => components[k]).filter(Boolean).map((c) => (
        <li key={c.label} className="grid grid-cols-[1fr_auto] gap-x-4 py-3">
          <span className="font-medium">{c.label}</span>
          <span className="text-right font-medium tabular-nums">{c.score}%</span>
          <span className="text-sm text-muted">{c.reason}</span>
          <span className="text-right text-sm text-muted tabular-nums">{c.points} of {c.weight} points</span>
        </li>
      ))}
    </ul>
  )
}

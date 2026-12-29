/** shadcn/ui-style building blocks: Radix behaviour, Tailwind styling, kept in the project so they can be changed. */
import { cva, type VariantProps } from 'class-variance-authority'
import { ChevronDown, LoaderCircle, X } from 'lucide-react'
import { Dialog as D, Slot, Switch as S, Tabs as T } from 'radix-ui'
import { createContext, useContext, useId, useState, type ComponentProps, type KeyboardEvent, type ReactNode } from 'react'
import { cn } from '@/lib/format'

const buttonStyles = cva(
  'inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors disabled:opacity-55 [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        primary: 'bg-navy text-white hover:bg-ink',
        accent: 'bg-violet text-white hover:bg-[#5542b8]',
        outline: 'border border-[#c9cfe3] bg-white hover:bg-wash',
        ghost: 'text-muted hover:bg-wash hover:text-ink',
        danger: 'border border-[#e9bcc3] bg-white text-bad hover:bg-bad-soft',
        link: 'h-auto! p-0! text-violet underline-offset-4 hover:underline',
      },
      size: { md: 'h-10 px-4', sm: 'h-8 px-3 text-sm', icon: 'size-9' },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)
export function Button({ className, variant, size, busy, asChild, children, disabled, ...p }: ComponentProps<'button'> & VariantProps<typeof buttonStyles> & { busy?: boolean; asChild?: boolean }) {
  const cls = cn(buttonStyles({ variant, size }), className)
  if (asChild) return <Slot.Root className={cls} {...p}>{children}</Slot.Root>
  return (
    <button type="button" className={cls} disabled={disabled || busy} aria-busy={busy || undefined} {...p}>
      {busy && <LoaderCircle className="animate-spin" />}
      {children}
    </button>
  )
}

const FieldId = createContext<{ id: string; hint?: string } | null>(null)
export function Field({ label, hint, children, className }: { label: string; hint?: ReactNode; children: ReactNode; className?: string }) {
  const id = useId()
  return (
    <FieldId.Provider value={{ id, hint: hint ? id + '-hint' : undefined }}>
      <div className={cn('min-w-0', className)}>
        <label htmlFor={id} className="mb-1.5 block text-sm font-medium">{label}</label>
        {children}
        {hint && <p id={id + '-hint'} className="mt-1.5 text-sm text-muted">{hint}</p>}
      </div>
    </FieldId.Provider>
  )
}
const useField = () => {
  const f = useContext(FieldId)
  return { id: f?.id, 'aria-describedby': f?.hint }
}
export const Input = ({ className, ...p }: ComponentProps<'input'>) => <input {...useField()} className={cn('field h-10', className)} {...p} />
export const Textarea = ({ className, ...p }: ComponentProps<'textarea'>) => <textarea {...useField()} className={cn('field min-h-24', className)} {...p} />
export function Select({ className, children, ...p }: ComponentProps<'select'>) {
  return (
    <div className={cn('relative', className)}>
      <select {...useField()} className="field h-10 appearance-none pr-9" {...p}>{children}</select>
      <ChevronDown className="pointer-events-none absolute top-3 right-3 size-4 text-muted" />
    </div>
  )
}

/** Type a value and press Enter or comma to add it. */
export function TagInput({ value, onChange, suggestions = [], placeholder, max = 100 }: { value: string[]; onChange: (v: string[]) => void; suggestions?: string[]; placeholder?: string; max?: number }) {
  const [text, setText] = useState('')
  const list = useId()
  const f = useField()
  const add = (raw: string) => {
    const items = raw.split(',').map((s) => s.trim()).filter(Boolean)
    const have = new Set(value.map((v) => v.toLowerCase()))
    const fresh = items.filter((i) => !have.has(i.toLowerCase()) && have.add(i.toLowerCase()))
    if (fresh.length) onChange([...value, ...fresh].slice(0, max))
    setText('')
  }
  const key = (e: KeyboardEvent<HTMLInputElement>) => {
    if ((e.key === 'Enter' || e.key === ',') && text.trim()) {
      e.preventDefault()
      add(text)
    } else if (e.key === 'Backspace' && !text && value.length) onChange(value.slice(0, -1))
  }
  return (
    <div className="field flex min-h-10 flex-wrap items-center gap-1.5 px-1.5 py-1.5 focus-within:border-violet">
      {value.map((v) => (
        <span key={v} className="flex max-w-full items-center gap-1 rounded bg-navy-soft py-0.5 pr-1 pl-2 text-sm">
          <span className="truncate">{v}</span>
          <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(value.filter((x) => x !== v))} className="rounded p-0.5 text-muted hover:text-ink"><X className="size-3.5" /></button>
        </span>
      ))}
      <input {...f} className="min-w-32 flex-1 bg-transparent px-1.5 text-[15px] outline-none" value={text} list={list} placeholder={value.length ? '' : placeholder} onKeyDown={key}
        onChange={(e) => (suggestions.includes(e.target.value) && !(e.nativeEvent as InputEvent).data ? add(e.target.value) : setText(e.target.value))} onBlur={() => text.trim() && add(text)} />
      {text.length > 0 && <datalist id={list}>{suggestions.filter((s) => s.toLowerCase().includes(text.toLowerCase())).slice(0, 12).map((s) => <option key={s} value={s} />)}</datalist>}
    </div>
  )
}

export function Switch({ label, hint, ...p }: ComponentProps<typeof S.Root> & { label: string; hint?: string }) {
  const id = useId()
  return (
    <div className="flex items-start justify-between gap-6 py-3">
      <div>
        <label htmlFor={id} className="font-medium">{label}</label>
        {hint && <p className="mt-0.5 text-sm text-muted">{hint}</p>}
      </div>
      <S.Root id={id} className="relative mt-0.5 h-6 w-10 shrink-0 rounded-full bg-[#9aa3c4] transition-colors data-[state=checked]:bg-violet" {...p}>
        <S.Thumb className="block size-5 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-[18px]" />
      </S.Root>
    </div>
  )
}

/** Buttons that act as checkboxes, for short lists of choices. */
export function Choices<V extends string>({ options, value, onChange, label }: { options: { value: V; label: string }[]; value: V[]; onChange: (v: V[]) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = value.includes(o.value)
        return (
          <button key={o.value} type="button" aria-pressed={on} onClick={() => onChange(on ? value.filter((v) => v !== o.value) : [...value, o.value])}
            className={cn('h-9 rounded-md border px-3 text-sm font-medium transition-colors', on ? 'border-violet bg-violet-soft text-[#4a39a8]' : 'border-[#c9cfe3] hover:bg-wash')}>{o.label}</button>
        )
      })}
    </div>
  )
}

export function Dialog({ open, onOpenChange, title, description, children, side }: { open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; description?: ReactNode; children: ReactNode; side?: boolean }) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <D.Content {...(description ? {} : { 'aria-describedby': undefined })}
          className={cn('fixed z-50 flex flex-col overflow-hidden bg-white shadow-2xl', side ? 'inset-y-0 right-0 w-full max-w-xl' : 'inset-x-0 bottom-0 max-h-[92dvh] rounded-t-xl sm:inset-auto sm:top-1/2 sm:left-1/2 sm:w-full sm:max-w-lg sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-xl')}>
          <div className="flex items-start justify-between gap-4 border-b px-5 py-4">
            <div className="min-w-0">
              <D.Title className="text-lg font-semibold tracking-tight">{title}</D.Title>
              {description && <D.Description className="mt-0.5 text-sm text-muted">{description}</D.Description>}
            </div>
            <D.Close className="-mr-1 rounded-md p-1.5 text-muted hover:bg-wash hover:text-ink" aria-label="Close"><X className="size-5" /></D.Close>
          </div>
          <div className="overflow-y-auto px-5 py-5">{children}</div>
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

export function Tabs({ tabs, value, onChange, children }: { tabs: { value: string; label: ReactNode }[]; value: string; onChange: (v: string) => void; children?: ReactNode }) {
  return (
    <T.Root value={value} onValueChange={onChange}>
      <T.List className="-mx-4 flex gap-6 overflow-x-auto border-b px-4 sm:mx-0 sm:px-0">
        {tabs.map((t) => (
          <T.Trigger key={t.value} value={t.value} className="-mb-px border-b-2 border-transparent py-2.5 font-medium whitespace-nowrap text-muted hover:text-ink data-[state=active]:border-violet data-[state=active]:text-ink">{t.label}</T.Trigger>
        ))}
      </T.List>
      {children}
    </T.Root>
  )
}
export const TabPanel = T.Content

export const Panel = ({ className, ...p }: ComponentProps<'section'>) => <section className={cn('rounded-lg border bg-white', className)} {...p} />
export const Skeleton = ({ className }: { className?: string }) => <div aria-hidden className={cn('animate-pulse rounded-md bg-[#eceff7]', className)} />

export function Empty({ icon: Icon, title, children, action }: { icon: React.ComponentType<{ className?: string }>; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start rounded-lg bg-wash px-6 py-8 sm:px-8">
      <Icon className="mb-3 size-6 text-violet" />
      <h2 className="text-lg">{title}</h2>
      <div className="mt-1 max-w-prose text-muted">{children}</div>
      {action && <div className="mt-4 flex flex-wrap gap-2">{action}</div>}
    </div>
  )
}
export function Failed({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-bad-soft px-5 py-4 text-bad">
      <span>{error instanceof Error ? error.message : 'This could not be loaded.'}</span>
      {retry && <Button size="sm" variant="outline" onClick={retry}>Try again</Button>}
    </div>
  )
}
export function Note({ tone = 'info', children, className }: { tone?: 'info' | 'warn' | 'good' | 'bad'; children: ReactNode; className?: string }) {
  const c = { info: 'bg-violet-soft', warn: 'bg-warn-soft text-warn', good: 'bg-good-soft text-good', bad: 'bg-bad-soft text-bad' }[tone]
  return <div className={cn('rounded-md px-4 py-3 text-[15px]', c, className)}>{children}</div>
}
export function PageHead({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[26px] leading-tight sm:text-3xl">{title}</h1>
        {children && <p className="mt-1.5 max-w-2xl text-muted">{children}</p>}
      </div>
      {action && <div className="flex flex-wrap gap-2">{action}</div>}
    </div>
  )
}

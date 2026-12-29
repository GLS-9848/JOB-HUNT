export type Category = 'excellent' | 'strong' | 'moderate' | 'low'
export type WorkMode = 'remote' | 'hybrid' | 'office'
export type Status = 'interested' | 'saved' | 'applied' | 'assessment' | 'interview' | 'selected' | 'rejected' | 'on_hold'

export interface Me { id: string; email: string; role: 'user' | 'admin'; full_name: string | null; ai_consent: boolean; ai_connected: boolean; email_connected: boolean; unread: number }
export interface Component { label: string; score: number; weight: number; points: number; reason: string }
export interface AiAnalysis { summary: string; strengths: string[]; concerns: string[]; advice: string[]; verdict: string }
export interface Match {
  score: number; category: Category; confidence: 'high' | 'medium' | 'low'; matching_skills: string[]; missing_skills: string[]; experience_gap: number; recommendation: string; hidden: boolean
  components?: Record<string, Component>; ai_analysis?: AiAnalysis | null
}
export interface Job {
  id: string; title: string; company: string; logo_url: string | null; location: string; work_mode: WorkMode | null; employment_type: string | null
  salary_min: number | null; salary_max: number | null; salary_currency: string | null; salary_text: string | null; salary_estimated: boolean
  exp_min: number | null; exp_max: number | null; exp_inferred: boolean; summary: string; posted_at: string | null; deadline: string | null; status: 'open' | 'closed' | 'unverified'
  first_seen_at: string; last_checked_at: string; is_snippet: boolean; mine: boolean; skills: { name: string; required: boolean }[]
  sources: { id: string; name: string; url: string; attribution: string | null; homepage: string }[]
  saved: boolean; application_status: Status | null; match: Match | null
  description?: string; education?: string | null; industries?: string[]; application_id?: string | null; already_added?: boolean
}
export interface JobPage { total: number; page: number; per_page: number; jobs: Job[] }
export interface SourceResult { source: string; name: string; status: 'ok' | 'cached' | 'limited' | 'error'; fetched: number; new: number; duplicates: number; message: string }
export interface Search { id: string; trigger: 'manual' | 'daily'; query: string; location: string; status: 'running' | 'done' | 'failed'; results: SourceResult[]; jobs_found: number; jobs_new: number; created_at: string; finished_at: string | null }
export interface Skill { name: string; kind: 'technical' | 'professional'; source?: string }
export interface Education { qualification: string; institution: string; year: string }
export interface Work { title: string; company: string; start: string; end: string; description: string }
export interface Project { name: string; description: string }
export interface Profile {
  full_name: string | null; contact_email: string | null; phone: string | null; location: string | null; links: string[]; headline: string | null; summary: string | null
  experience_years: number | null; education_level: number | null; education: Education[]; work_history: Work[]; projects: Project[]; certifications: string[]; industries: string[]
  notice_period_days: number | null; available_from: string | null; skills: Skill[]; completeness: { percent: number; todo: string[] }
}
export interface Preferences {
  job_titles: string[]; cities: string[]; countries: string[]; work_modes: WorkMode[]; expected_salary: number | null; salary_currency: string; match_weights: Record<string, number>
  daily_search_enabled: boolean; daily_search_hour: number; timezone: string; email_frequency: 'instant' | 'daily' | 'weekly' | 'off'; notify: Record<string, boolean>; follow_up_days: number
}
export interface Resume {
  id: string; filename: string; size_bytes: number; is_primary: boolean; parsed_by: 'rules' | 'ai'; created_at: string; notice?: string
  analysis: { missing_skills?: { skill: string; jobs: number; share: number }[]; jobs_considered?: number; improvements?: { title: string; detail: string }[] }
}
export interface Meta {
  skills: Skill[]; cities: string[]; countries: { code: string; name: string }[]; industries: string[]; degrees: { level: number; name: string }[]
  weights: { key: string; label: string; default: number }[]; notification_types: { key: string; label: string }[]
}
export interface Interview {
  id: string; application_id: string; round_name: string; scheduled_at: string; mode: 'video' | 'phone' | 'in_person'; place: string; interviewer: string; feedback: string
  outcome: 'scheduled' | 'passed' | 'failed' | 'cancelled'; title?: string; company?: string; job_id?: string | null
}
export interface Application {
  id: string; job_id: string | null; title: string; company: string; location: string; url: string | null; status: Status; position: number; applied_on: string | null; deadline: string | null
  follow_up_on: string | null; recruiter_name: string | null; recruiter_email: string | null; recruiter_phone: string | null; notes: string; feedback: string; created_at: string; updated_at: string
  score: number | null; interviews: Interview[]; documents: { id: string; filename: string; size_bytes: number; created_at: string }[]; events?: { id: string; text: string; at: string }[]
}
export interface Board { statuses: { key: Status; label: string }[]; applications: Application[] }
export interface Dashboard {
  stats: Record<'jobs' | 'new_today' | 'excellent' | 'strong' | 'saved' | 'applied' | 'interviews' | 'rejected', number>
  bands: Record<Category, number>; stages: Partial<Record<Status, number>>; per_day: { date: string; jobs: number; strong: number }[]; top: Job[]
  interviews: { id: string; application_id: string; title: string; company: string; round_name: string; scheduled_at: string; mode: string }[]
  last_search: Search | null; sources_on: number; completeness: { percent: number; todo: string[] }; daily_search: { enabled: boolean; hour: number }
}
export interface Source {
  id: string; name: string; access: 'open' | 'key' | 'boards' | 'none'; homepage: string; about: string; docs_url: string | null; setup: string[]
  state: 'unavailable' | 'needs_setup' | 'off' | 'error' | 'connected' | 'ready'; enabled: boolean; jobs: number; last_success_at: string | null; last_error: string | null; search_url: string | null
  daily_quota: number | null; quota_used: number; credentials?: { key: string; label: string; secret: boolean; saved: boolean }[]; options?: { key: string; label: string; help: string; value: string }[]; boards?: string[] | null
}
export interface AdminSettings {
  ai: { provider: '' | 'anthropic' | 'openai_compatible'; model: string; base_url: string; auto_analyse: number; key_saved: boolean; default_model: string }
  email: { host: string; port: number; security: 'starttls' | 'ssl' | 'none'; username: string; from_address: string; password_saved: boolean }
}
export interface ChatMessage { id: string; role: 'user' | 'assistant'; content: string; warnings: string[]; created_at: string }
export interface Notice { id: string; type: string; title: string; body: string; link: string | null; read_at: string | null; email_status: string; created_at: string }

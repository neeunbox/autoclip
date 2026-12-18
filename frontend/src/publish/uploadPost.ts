/** 해외 게시(Upload-Post)의 순수 로직. 백엔드 pick_preset / 비공개 필드 규약과 일치시킴. */

export const VERTICAL_PLATFORMS = ['tiktok', 'instagram', 'youtube', 'facebook', 'threads', 'pinterest'] as const

export const PLATFORM_LABEL: Record<string, string> = {
  tiktok: 'TikTok',
  instagram: 'Instagram',
  youtube: 'YouTube',
  facebook: 'Facebook',
  linkedin: 'LinkedIn',
  x: 'X',
  threads: 'Threads',
  pinterest: 'Pinterest',
  bluesky: 'Bluesky',
  reddit: 'Reddit',
  discord: 'Discord',
  telegram: 'Telegram',
  google_business: 'Google Business',
  mastodon: 'Mastodon',
  wordpress: 'WordPress',
  bilibili: 'Bilibili',
}

export type PublishVisibility = 'private' | 'public'

export function platformLabel(platform: string): string {
  return PLATFORM_LABEL[platform] || platform
}

/** 프리셋을 지정하지 않았을 때의 규칙: 세로형 플랫폼이 있으면 9:16 shorts, 없으면 원본 화면. 명령줄에 --preset이 없을 때 이것을 사용. */
export function pickPreset(platforms: string[]): 'shorts' | 'original' {
  return platforms.some((p) => (VERTICAL_PLATFORMS as readonly string[]).includes(p)) ? 'shorts' : 'original'
}

/**
  * 게시 페이지의 완성본 규격은 게시할 계정을 따름.
  * 세로형은 9:16이며 잘라내지 않음(douyin). Bilibili에만 게시할 때는 가로형, 가로형 해외 계정만 있으면 원본 화면.
 */
export function renderPreset(platforms: string[]): 'douyin' | 'bilibili' | 'original' {
  if (!platforms.length) return 'douyin'
  if (platforms.some((p) => (VERTICAL_PLATFORMS as readonly string[]).includes(p))) return 'douyin'
  if (platforms.includes('bilibili')) return 'bilibili'
  return 'original'
}

/** 게시 페이지에서 체크할 수 있는 목적지: Upload-Post에 연결된 것에, 설정된 Bilibili를 더함. */
export function publishDestinations(connected: string[], bilibili: boolean): string[] {
  const list = connected.filter((p) => p !== 'bilibili')
  if (bilibili) list.push('bilibili')
  return list
}

/** 연결된 세로형 플랫폼을 기본 체크하고, 하나도 없으면 연결된 플랫폼 전체를 체크. */
export function defaultPlatforms(connected: string[]): string[] {
  const vertical = connected.filter((p) => (VERTICAL_PLATFORMS as readonly string[]).includes(p))
  return vertical.length ? vertical : connected.slice()
}

export const PRIVATE_CAPABLE_PLATFORMS = new Set(['youtube', 'tiktok', 'bilibili'])

/** 「나만 보기」 모드에서 비공개 게시를 지원하지 않는 플랫폼 목록을 반환(Fail-Closed 화이트리스트 검증). */
export function unsupportedPrivatePlatforms(platforms: string[]): string[] {
  return platforms.filter((p) => !PRIVATE_CAPABLE_PLATFORMS.has(p))
}

/**
  * 「나만 보기」는 문서에서 약속한 필드만 포함: TikTok privacy_level=SELF_ONLY, YouTube privacyStatus=private.
  * 공개는 필드를 덧붙이지 않아, 관련 없는 플랫폼에 비공개 파라미터가 함께 나가지 않게 함.
 */
export function privateExtra(platforms: string[], visibility: PublishVisibility): Record<string, string> {
  if (visibility !== 'private') return {}
  const extra: Record<string, string> = {}
  if (platforms.includes('tiktok')) extra.privacy_level = 'SELF_ONLY'
  if (platforms.includes('youtube')) extra.privacyStatus = 'private'
  return extra
}

export type ScheduleResult =
  | { ok: true; scheduled_date?: string; timezone?: string }
  | { ok: false; reason: 'empty' | 'past' }

/** 지금 게시는 시간을 붙이지 않음. 예약은 로컬 시간이 현재보다 늦어야 하므로 초를 ISO로 채우고, 시간대는 호출자에게 맡김. */
export function buildSchedule(when: 'now' | 'later', localValue: string, timeZone: string, nowMs: number): ScheduleResult {
  if (when === 'now') return { ok: true }
  const value = localValue.trim()
  if (!value) return { ok: false, reason: 'empty' }
  const parsed = Date.parse(value)
  if (Number.isNaN(parsed) || parsed <= nowMs) return { ok: false, reason: 'past' }
  return {
    ok: true,
    scheduled_date: value.length === 16 ? `${value}:00` : value,
    timezone: timeZone || 'UTC',
  }
}

export function recordStatusKey(status: string | undefined): string {
  if (status === 'scheduled') return '예약됨'
  if (status === 'cancelled') return '취소됨'
  if (status === 'partial' || status === 'partial_failed') return 'publish.calendar.status_partial'
  if (status === 'failed' || status === 'not_found') return '게시에 실패했습니다'
  if (status === 'completed') return '게시됨'
  return '처리 중'
}

const WEEK_OFFSETS = [0, 2, 4]
const BUSY_RECORD = new Set(['scheduled', 'submitted', 'completed', 'processing', 'pending', 'running', 'queued'])

export interface WeekClip {
  id: string
  title: string
  score: number
}

export interface WeekRecord {
  clip_id?: string
  title?: string
  status?: string
  scheduled_date?: string | null
  submitted_at?: string
}

export interface WeekSlotPlan {
  at: Date
  stamp: string
  state: 'new' | 'taken' | 'empty'
  clipId?: string
  title?: string
  score?: number
}

export function localStamp(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

export function dayKey(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function recordInstant(record: { scheduled_date?: string | null; submitted_at?: string }): Date | null {
  const raw = record.scheduled_date || record.submitted_at
  if (!raw) return null
  const date = new Date(raw)
  return Number.isNaN(date.getTime()) ? null : date
}

/** 월요일로 시작하는 6주 격자. month는 0부터 시작. */
export function monthCells(year: number, month: number): { date: Date; inMonth: boolean }[] {
  const first = new Date(year, month, 1)
  const offset = (first.getDay() + 6) % 7
  const start = new Date(year, month, 1 - offset)
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start)
    date.setDate(start.getDate() + index)
    return { date, inMonth: date.getMonth() === month }
  })
}

function mondayOf(now: Date): Date {
  const date = new Date(now)
  const diff = date.getDay() === 0 ? -6 : 1 - date.getDay()
  date.setDate(date.getDate() + diff)
  date.setHours(0, 0, 0, 0)
  return date
}

function slotsFromMonday(monday: Date): Date[] {
  return WEEK_OFFSETS.map((offset) => {
    const date = new Date(monday)
    date.setDate(monday.getDate() + offset)
    date.setHours(9, 0, 0, 0)
    return date
  })
}

/** 이번 주에 아직 오지 않은 월·수·금 09:00. 모두 지났으면 다음 주를 사용. */
export function upcomingWeekSlots(now: Date): Date[] {
  const monday = mondayOf(now)
  const current = slotsFromMonday(monday).filter((slot) => slot.getTime() > now.getTime())
  if (current.length) return current
  const next = new Date(monday)
  next.setDate(monday.getDate() + 7)
  return slotsFromMonday(next)
}

function sameMinute(left: Date, right: Date): boolean {
  return left.getFullYear() === right.getFullYear()
    && left.getMonth() === right.getMonth()
    && left.getDate() === right.getDate()
    && left.getHours() === right.getHours()
    && left.getMinutes() === right.getMinutes()
}

/** 아직 게시되지 않았고 일정에도 없는 클립. 실패·취소된 것은 다시 예약 가능. */
export function remainingClips(clips: WeekClip[], records: WeekRecord[]): WeekClip[] {
  const busyIds = new Set(records.filter((record) => BUSY_RECORD.has(record.status || '') && record.clip_id).map((record) => record.clip_id as string))
  return clips.filter((clip) => clip.id && !busyIds.has(clip.id))
}

/** 월간 달력은 기본적으로 다음 미래 일정이 있는 달에 머무르고, 없으면 오늘에 머무름. month는 0부터 시작. */
export function focusMonth(records: WeekRecord[], now: Date): { year: number; month: number } {
  const upcoming = records
    .filter((record) => record.status === 'scheduled')
    .map((record) => recordInstant(record))
    .filter((date): date is Date => !!date && date.getTime() > now.getTime())
    .sort((a, b) => a.getTime() - b.getTime())
  const focus = upcoming[0] || now
  return { year: focus.getFullYear(), month: focus.getMonth() }
}

/** 고득점 우선. 이미 게시했거나 예약한 클립은 빈 시간대를 차지하지 않으며, 기존 일정과 겹치는 시간은 그 기록에 비워 둠. */
export function planWeek(clips: WeekClip[], records: WeekRecord[], now: Date): WeekSlotPlan[] {
  const ranked = remainingClips(clips, records)
    .sort((a, b) => (b.score || 0) - (a.score || 0) || a.title.localeCompare(b.title))
  let index = 0
  return upcomingWeekSlots(now).map((at) => {
    const taken = records.find((record) => record.status === 'scheduled' && record.scheduled_date && sameMinute(new Date(record.scheduled_date), at))
    const stamp = localStamp(at)
    if (taken) return { at, stamp, state: 'taken', title: taken.title, clipId: taken.clip_id }
    const clip = ranked[index]
    index += 1
    if (!clip) return { at, stamp, state: 'empty' }
    return { at, stamp, state: 'new', clipId: clip.id, title: clip.title, score: clip.score }
  })
}

export function recordTone(status: string | undefined): 'ok' | 'error' | 'accent' | 'muted' {
  if (status === 'completed') return 'ok'
  if (status === 'failed' || status === 'not_found' || status === 'partial' || status === 'partial_failed') return 'error'
  if (status === 'cancelled') return 'muted'
  return 'accent'
}

export function readApiDetail(err: unknown, fallback: string): string {
  if (!err || typeof err !== 'object') return fallback
  const detail = (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (typeof item === 'string') return item
      if (item && typeof item === 'object' && 'msg' in item && typeof (item as { msg: unknown }).msg === 'string') {
        return (item as { msg: string }).msg
      }
      return ''
    }).filter(Boolean)
    if (parts.length) return parts.join('；')
  }
  const message = (err as { message?: unknown }).message
  return typeof message === 'string' && message.trim() ? message : fallback
}

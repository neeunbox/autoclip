/**
 * 핵심 업무 이벤트(ROADMAP.md Phase 0 참고: 가져오기 / 영상 생성 / 실패 / 키 설정).
 *
 * 이벤트 이름과 페이로드 타입을 여기서 일괄 정의해, 문자열이 여기저기 흩어지지 않게 한다.
 * 모든 capture는 trackEvent를 거치며, 초기화 전이거나 꺼져 있으면 자동으로 no-op이 된다.
 */
import { captureBusinessEvent } from './posthog'
import { telemetryProvider } from './successRateContract'
import { hasTrackingParam } from './trackingUrl'

export { hasTrackingParam }

export const AnalyticsEvent = {
  /** 소재 가져오기(영상을 업로드/선택해 프로젝트 시작) */
  VideoImported: 'video_imported',
  /** Legacy: one downloadVideo call received a file and triggered browser download. */
  ClipsExported: 'clips_exported',
  /** 핵심 흐름 실패(가져오기/전사/클립 분할/내보내기 중 어느 단계든) */
  ProcessingFailed: 'processing_failed',
  /** LLM API key 설정/갱신 */
  ApiKeyConfigured: 'api_key_configured',
  /** 스폰서의 가입 / 연동 안내 링크 열기(어느 업체인지, 어느 진입점인지, 귀속 파라미터가 있는지만 기록) */
  SponsorLinkOpened: 'sponsor_link_opened',
  /** 사용자가 공급자 연결을 추가하거나 저장(허용 목록 enum/불리언만 보고하며 Key / BaseURL은 절대 포함하지 않음) */
  ProviderConnectionSaved: 'provider_connection_saved',
  /** 과거 호환용 이벤트. 현재 실제 소재가 있는 예시는 example_project_open_* 와 example_project_viewed 를 사용 */
  ExampleProjectOpened: 'example_project_opened',
} as const

export type AnalyticsEventName =
  (typeof AnalyticsEvent)[keyof typeof AnalyticsEvent]

export type ProviderSavePlacement = 'home_setup' | 'import_card' | 'settings'

const openedSponsorOutlinks = new Set<string>()

function normProviderId(id: string | null | undefined): string {
  return typeof id === 'string' ? id.trim().toLowerCase() : ''
}

export function hasOpenedSponsorOutlink(provider: string | null | undefined): boolean {
  const key = normProviderId(provider)
  return Boolean(key && openedSponsorOutlinks.has(key))
}

export function resetOpenedSponsorOutlinksForTests(): void {
  openedSponsorOutlinks.clear()
}

/** 범용 트래킹 진입점. posthog가 초기화되지 않았거나 opt-out 상태이면 no-op(내부에서 처리됨). */
const LEGACY_EVENTS = new Set<AnalyticsEventName>([
  AnalyticsEvent.VideoImported,
  AnalyticsEvent.ClipsExported,
  AnalyticsEvent.ProcessingFailed,
  AnalyticsEvent.ApiKeyConfigured,
  AnalyticsEvent.ExampleProjectOpened,
])

function trackEvent(
  name: AnalyticsEventName,
  properties?: Record<string, string | number | boolean | undefined>,
): void {
  captureBusinessEvent(name, LEGACY_EVENTS.has(name) ? { ...properties, legacy: true } : properties)
}

export function trackVideoImported(props?: {
  source?: 'upload' | 'url' | 'local'
  fileType?: string
  durationSec?: number
  sizeBytes?: number
}): void {
  trackEvent(AnalyticsEvent.VideoImported, props)
}

export function trackClipsExported(props?: {
  clipCount?: number
  durationSec?: number
  withSubtitles?: boolean
  exportType?: 'clip' | 'collection' | 'project'
}): void {
  trackEvent(AnalyticsEvent.ClipsExported, props)
}

export function trackProcessingFailed(props: {
  stage: 'import' | 'transcribe' | 'analyze' | 'clip' | 'export' | 'other'
  message?: string
  code?: string | number
}): void {
  // Never send arbitrary exception text (may contain tokens, URLs or local paths).
  trackEvent(AnalyticsEvent.ProcessingFailed, { stage: props.stage, code: props.code })
}

export function trackSponsorLinkOpened(props: {
  sponsor: string
  target: 'register' | 'guide' | 'referral'
  placement: 'settings_model' | 'home_setup' | 'import_card'
  has_tracking_param?: boolean
}): void {
  const sponsor = normProviderId(props.sponsor)
  if (sponsor) openedSponsorOutlinks.add(sponsor)
  const payload: Record<string, string | boolean> = {
    sponsor: props.sponsor,
    target: props.target,
    placement: props.placement,
  }
  if (typeof props.has_tracking_param === 'boolean') {
    payload.has_tracking_param = props.has_tracking_param
  }
  trackEvent(AnalyticsEvent.SponsorLinkOpened, payload)
}

const SAFE_HOST_RE = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*)$/

function safeBaseUrlHost(host: string | null | undefined): string | undefined {
  if (typeof host !== 'string') return undefined
  const norm = host.trim().toLowerCase()
  if (!norm) return undefined
  return norm === 'local' || SAFE_HOST_RE.test(norm) ? norm : undefined
}

const SAFE_SPONSOR_ID_RE = /^[a-z][a-z0-9_-]{1,31}$/

export function trackProviderConnectionSaved(props: {
  provider: string
  is_sponsor: boolean
  sponsor_id?: string
  came_from_outlink?: boolean
  placement: ProviderSavePlacement
  base_url_host?: string
}): void {
  const raw = normProviderId(props.provider)
  if (!raw) return
  const provider = telemetryProvider(raw)
  const rawSponsorId = normProviderId(props.sponsor_id)
  const sponsorId = SAFE_SPONSOR_ID_RE.test(rawSponsorId) ? rawSponsorId : undefined
  const placement: ProviderSavePlacement =
    props.placement === 'home_setup' || props.placement === 'import_card' ? props.placement : 'settings'
  const cameFromOutlink = typeof props.came_from_outlink === 'boolean'
    ? props.came_from_outlink
    : (
        (sponsorId ? hasOpenedSponsorOutlink(sponsorId) : false)
        || hasOpenedSponsorOutlink(raw)
        || hasOpenedSponsorOutlink(provider)
      )
  const host = safeBaseUrlHost(props.base_url_host)
  const payload: Record<string, string | boolean> = {
    provider,
    is_sponsor: Boolean(props.is_sponsor),
    came_from_outlink: cameFromOutlink,
    placement,
  }
  if (sponsorId) payload.sponsor_id = sponsorId
  if (host) payload.base_url_host = host
  trackEvent(AnalyticsEvent.ProviderConnectionSaved, payload)
}

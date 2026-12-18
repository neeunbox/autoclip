/**
 * PostHog 제품 분석 / 트래킹
 *
 * 설계 목표(ROADMAP.md Phase 0 참고): 익명, 끌 수 있음, 로컬 버퍼링.
 * - 익명: 기본적으로 PII를 수집하지 않으며, 로그인 전에는 익명 기기 ID를 쓴다. person profiles는 identify 이후에만 생성된다.
 * - 끌 수 있음: 사용자가 설정에서 끌 수 있고(opt-out), 상태는 localStorage에 유지되어 앱을 다시 시작해도 적용된다.
 * - 로컬 버퍼링: posthog-js는 기본적으로 메모리에서 이벤트를 모아 두므로, 네트워크가 끊기거나 프록시를 종료해도 주요 흐름에 영향이 없다.
 *
 * VITE_PUBLIC_POSTHOG_KEY가 설정되지 않으면 이 모듈은 전부 no-op이며,
 * 따라서 dev 환경(key 없음)이 운영 데이터를 오염시키지 않는다.
 */
import posthog from 'posthog-js'
import { apiConfigManager } from '../utils/apiConfig'
import { routeName, type Properties } from './workflow'
import { nativeRuntime, runtimeProperties } from './runtime'

export const POSTHOG_KEY = import.meta.env.VITE_PUBLIC_POSTHOG_KEY as string | undefined
export const POSTHOG_HOST =
  (import.meta.env.VITE_PUBLIC_POSTHOG_HOST as string | undefined) ??
  'https://us.i.posthog.com'

/** 사용자 트래킹 스위치 설정의 저장 키(true = 수집 꺼짐). */
const OPT_OUT_STORAGE_KEY = 'autoclip.analytics.optOut'

let initialized = false
let flagsNetworkEnabled = false
let preferenceOverride: boolean | undefined
let publishedDistinctId = ''
let pendingDistinctId = ''
let retryIdentity = false
let watchingIdentity = false
let identityRetryTimer: ReturnType<typeof setTimeout> | undefined
let identityRetries = 0
let publishedConsent: boolean | undefined
let inflightConsent: boolean | undefined
let backendDistinctId = ''
let privacyResolved = false
let privacyInflight = false
let watchingConsent = false
const preferenceListeners = new Set<() => void>()
let consentRetries = 0
let consentRetryTimer: ReturnType<typeof setTimeout> | undefined
const ANONYMOUS_ID = /^(?:[A-Fa-f0-9]{32}|[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12})$/

/** Persist the SDK's anonymous id so backend events join the same person and experiment. */
function publishAnonymousId(): void {
  if (!initialized || !isAnalyticsEnabled() || typeof fetch !== 'function') return
  let id = ''
  try { id = String(posthog.get_distinct_id?.() || '') } catch { return }
  if (!ANONYMOUS_ID.test(id) || id === publishedDistinctId) return
  // The SDK id is frozen at launch. A newer id already in analytics.json must win.
  if (privacyInflight) return
  const launchId = nativeRuntime().distinct_id
  if (backendDistinctId && id === launchId && id !== backendDistinctId) return
  syncSentryUser(id)
  // Packaged webviews cannot PUT to the initial relative /api/v1 URL.
  if (typeof window !== 'undefined' && ('__TAURI_INTERNALS__' in window || '__TAURI__' in window)
      && !apiConfigManager.isReady()) return
  // The desktop API port often arrives while the first attempt is still in flight.
  if (pendingDistinctId) {
    retryIdentity = true
    return
  }
  pendingDistinctId = id
  retryIdentity = false
  const controller = typeof AbortController === 'function' ? new AbortController() : undefined
  const timeout = controller ? setTimeout(() => controller.abort(), 5000) : undefined
  const finish = (ok: boolean) => {
    if (timeout !== undefined) clearTimeout(timeout)
    if (pendingDistinctId === id) pendingDistinctId = ''
    if (ok && isAnalyticsEnabled()) {
      publishedDistinctId = id
      backendDistinctId = id
      identityRetries = 0
      if (retryIdentity) {
        retryIdentity = false
        publishAnonymousId()
      }
    } else if (retryIdentity && isAnalyticsEnabled()) {
      retryIdentity = false
      publishAnonymousId()
    } else if (isAnalyticsEnabled() && identityRetries < 5 && typeof setTimeout === 'function') {
      // A ready port can still race a restart or a failed first request.
      if (identityRetryTimer !== undefined) clearTimeout(identityRetryTimer)
      identityRetryTimer = setTimeout(() => {
        identityRetryTimer = undefined
        publishAnonymousId()
      }, 1000 * 2 ** identityRetries++)
    }
  }
  try {
    const base = String(apiConfigManager.getBaseUrl() || '/api/v1').replace(/\/$/, '')
    void fetch(`${base}/settings/analytics-identity`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ distinct_id: id }),
      ...(controller ? { signal: controller.signal } : {}),
    }).then((response) => finish(Boolean(response?.ok))).catch(() => finish(false))
  } catch {
    finish(false)
  }
}

/**
 * Tell the backend about an opt-out so backend Sentry (API and worker processes) stops
 * attaching the anonymous user.id. Once the backend is ready the persisted preference is
 * synced (on or off), so a re-enable whose write failed cannot leave UI=on / backend=off.
 *
 * X2r: mark published only after a successful PUT; retry failures; serialize so a rapid
 * toggle cannot leave UI=off / backend=on (one in-flight request, then sync to latest).
 */
/**
 * the preference the backend should hold. If the saved preference cannot be
 * read (localStorage throws) and the user has not chosen in this session, only "off"
 * may be sent — never "on".
 */
/** No saved choice yet. An explicit on/off, or storage that cannot be read, is not implicit. */
function implicitAnalyticsDefault(): boolean {
  if (preferenceOverride !== undefined) return false
  try {
    return localStorage.getItem(OPT_OUT_STORAGE_KEY) === null
  } catch {
    return false
  }
}

function stopCapturing(): void {
  const optOut = posthog.opt_out_capturing as (options?: { captureEventName?: string | null }) => void
  try {
    optOut({ captureEventName: null })
  } catch {
    try { posthog.opt_out_capturing() } catch { /* analytics cannot break settings */ }
  }
  disableFlagNetwork()
  publishedDistinctId = ''
  if (identityRetryTimer !== undefined) clearTimeout(identityRetryTimer)
  identityRetryTimer = undefined
  identityRetries = 0
  if (consentRetryTimer !== undefined) clearTimeout(consentRetryTimer)
  consentRetryTimer = undefined
  consentRetries = 0
  syncSentryUser(null)
}

function adoptBackendOptOut(): void {
  preferenceOverride = false
  try { localStorage.setItem(OPT_OUT_STORAGE_KEY, 'true') } catch { /* this session still stays off */ }
  for (const listener of preferenceListeners) { try { listener() } catch { /* isolate observers */ } }
  if (initialized) stopCapturing()
}

function consentIntent(): boolean {
  if (!POSTHOG_KEY) return false
  // re-read the shared storage on every send/retry. Another window may have turned
  // analytics off since this one queued an "on"; storage OFF always wins over a stale intent.
  // an explicit session OFF wins even when the storage write failed and storage
  // still reads the old "on" — otherwise "off" would never be sent.
  if (preferenceOverride === false) return false
  try {
    // Shared storage OFF still vetoes a stale session/queued "on".
    return localStorage.getItem(OPT_OUT_STORAGE_KEY) !== 'true'
  } catch {
    return false
  }
}

function publishConsent(): void {
  const enabled = consentIntent()
  if (typeof fetch !== 'function') return
  if (!watchingConsent) {
    watchingConsent = true
    try { apiConfigManager.addListener(() => publishConsent()) } catch { /* port can arrive later */ }
  }
  if (typeof window !== 'undefined' && ('__TAURI_INTERNALS__' in window || '__TAURI__' in window)
      && !apiConfigManager.isReady()) return
  // An implicit "on" must not overwrite a backend opt-out. Ask once, then PUT the result.
  // A fetch that throws in the same turn (tests, unreachable host) must not swallow the
  // identity PUT that init issues before the next microtask.
  if (implicitAnalyticsDefault() && !privacyResolved && !privacyInflight) {
    privacyInflight = true
    const release = (waited: boolean) => {
      privacyInflight = false
      privacyResolved = true
      if (waited) {
        publishConsent()
        publishAnonymousId()
      }
    }
    try {
      const base = String(apiConfigManager.getBaseUrl() || '/api/v1').replace(/\/$/, '')
      const pending = fetch(`${base}/settings/privacy`, { method: 'GET' })
      if (pending && typeof (pending as Promise<Response>).then === 'function') {
        void (pending as Promise<Response>).then(async (response) => {
          if (!response?.ok || typeof response.json !== 'function') return
          const body = await response.json()
          if (body && typeof body.distinct_id === 'string' && ANONYMOUS_ID.test(body.distinct_id)) {
            backendDistinctId = body.distinct_id
          }
          if (body && body.analytics === false && implicitAnalyticsDefault()) adoptBackendOptOut()
        }).catch(() => undefined).then(() => release(true))
        return
      }
    } catch { /* unknown backend keeps today's consent PUT */ }
    release(false)
  }
  // Already in sync and nothing in flight. publishedConsent === undefined means the
  // backend state is unknown (fresh launch, or a PUT whose response was lost), so the
  // latest preference is always sent — including "on" (startup sync, lost response).
  if (inflightConsent === undefined && publishedConsent === enabled) return
  // One in-flight PUT at a time; finish() re-enters with the latest UI value.
  if (inflightConsent !== undefined) return

  inflightConsent = enabled
  const controller = typeof AbortController === 'function' ? new AbortController() : undefined
  const timeout = controller ? setTimeout(() => controller.abort(), 5000) : undefined
  const finish = (ok: boolean) => {
    if (timeout !== undefined) clearTimeout(timeout)
    const sent = inflightConsent
    inflightConsent = undefined
    if (ok) {
      publishedConsent = sent
      consentRetries = 0
      // UI may have moved while the PUT was in flight — sync to the latest preference.
      if (publishedConsent !== consentIntent()) publishConsent()
      return
    }
    // The backend may or may not have applied the PUT (e.g. written but response lost):
    // forget what we think it holds so the next intent is never skipped as "in sync".
    publishedConsent = undefined
    if (consentRetries < 5 && typeof setTimeout === 'function') {
      // Retry against whatever the UI wants now (not a stale mid-toggle value).
      if (consentRetryTimer !== undefined) clearTimeout(consentRetryTimer)
      consentRetryTimer = setTimeout(() => {
        consentRetryTimer = undefined
        publishConsent()
      }, 1000 * 2 ** consentRetries++)
      return
    }
    if (!consentIntent() && typeof setTimeout === 'function') {
      // an opt-out never gives up. Keep retrying (capped) until the API recovers.
      if (consentRetryTimer !== undefined) clearTimeout(consentRetryTimer)
      consentRetryTimer = setTimeout(() => {
        consentRetryTimer = undefined
        publishConsent()
      }, 30000)
      return
    }
    consentRetries = 0
    // Exhausted for "on"; a later toggle or apiConfig listener will try again.
  }
  try {
    const base = String(apiConfigManager.getBaseUrl() || '/api/v1').replace(/\/$/, '')
    void fetch(`${base}/settings/analytics-consent`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
      ...(controller ? { signal: controller.signal } : {}),
    }).then((response) => finish(Boolean(response?.ok))).catch(() => finish(false))
  } catch {
    finish(false)
  }
}

let sentryUserSink: ((id: string | null) => void) | null = null
let lastSentryUserId: string | null | undefined = undefined

/** Wire Sentry anonymous user sync from main.tsx without a mixed static+dynamic import. */
export function registerSentryUserSync(sink: (id: string | null) => void): void {
  sentryUserSink = sink
  if (lastSentryUserId !== undefined) {
    try { sink(lastSentryUserId) } catch { /* identity cannot break analytics */ }
  }
}

function syncSentryUser(id: string | null): void {
  lastSentryUserId = id
  if (!sentryUserSink) return
  try {
    sentryUserSink(id)
  } catch { /* identity cannot break analytics */ }
}

function watchAnonymousId(): void {
  if (watchingIdentity) return
  watchingIdentity = true
  try { apiConfigManager.addListener(() => {
    identityRetries = 0
    publishAnonymousId()
  }) } catch { /* backend port can arrive later */ }
}

const remoteFlagListeners = new Set<() => void>()
export function onAnalyticsPreferenceChange(listener: () => void): () => void {
  preferenceListeners.add(listener)
  return () => { preferenceListeners.delete(listener) }
}
export function subscribeRemoteFlags(listener: () => void): () => void {
  remoteFlagListeners.add(listener)
  return () => { remoteFlagListeners.delete(listener) }
}
// W157-N3: posthog-js restores the previous session's flags from its own persistence
// before the network answers. After an upgrade those are the old version's values
// (e.g. pkg_templates_v1=false from the 1.5.6 cohort), so ignore them until this
// session's flag response arrives.
let remoteFlagsFresh = false
export function markRemoteFlagsResponse(errorsLoading?: boolean): void {
  if (!errorsLoading) remoteFlagsFresh = true
  notifyRemoteFlags()
}
function notifyRemoteFlags() {
  for (const listener of remoteFlagListeners) {
    try { listener() } catch { /* flag subscribers cannot break analytics */ }
  }
}

/**
 * Already-loaded flag value. Never calls the network.
 * Returns undefined unless analytics is on and flag requests were enabled at init.
 */
export function readLoadedFlag(name: string): unknown {
  if (!initialized || !flagsNetworkEnabled || !isAnalyticsEnabled() || !remoteFlagsFresh) return undefined
  try {
    const variants = posthog.featureFlags?.getFlagVariants?.()
    if (!variants || typeof variants !== 'object' || !Object.prototype.hasOwnProperty.call(variants, name)) return undefined
    const value = variants[name]
    return typeof value === 'boolean' || typeof value === 'string' ? value : undefined
  } catch {
    return undefined
  }
}

/**
 * Properties PostHog evaluates flags against. `app_version` is the desktop
 * version as plain MAJOR.MINOR.PATCH (e.g. "1.5.7") so release conditions can
 * use the semver operators (`app_version` >= 1.5.7). Sent as flag-only person
 * properties (no person profile is created; person_profiles stays
 * identified_only) and registered as a super property for events.
 */
export function flagPersonProperties(): { app_version: string } {
  const raw = String(import.meta.env.VITE_APP_VERSION || '').trim().replace(/^v/i, '')
  return { app_version: raw || 'unknown' }
}

type FlagPropsTarget = {
  register?: (props: Properties) => void
  setPersonPropertiesForFlags?: (props: Properties, reload?: boolean) => void
}

function applyFlagProperties(target: FlagPropsTarget) {
  try {
    const props = flagPersonProperties()
    target.register?.({ ...props, ...runtimeProperties() })
    // reload=false: callers either run before the first flag request (loaded) or reload right after.
    target.setPersonPropertiesForFlags?.(props, false)
  } catch { /* analytics cannot break the app */ }
}

function enableFlagNetwork() {
  flagsNetworkEnabled = true
  applyFlagProperties(posthog)
  try {
    posthog.set_config?.({ advanced_disable_flags: false })
    posthog.featureFlags?.setReloadingPaused?.(false)
    posthog.reloadFeatureFlags?.()
  } catch { /* analytics cannot break settings */ }
  notifyRemoteFlags()
}

function disableFlagNetwork() {
  flagsNetworkEnabled = false
  try {
    posthog.set_config?.({ advanced_disable_flags: true })
    posthog.featureFlags?.setReloadingPaused?.(true)
  } catch { /* analytics cannot break settings */ }
  notifyRemoteFlags()
}

/** Never let analytics failures change a successful product operation. */
export function captureBusinessEvent(name: string, properties: Properties = {}): boolean {
  if (!initialized || !isAnalyticsEnabled()) return false
  try {
    return posthog.capture(name, {
      ...properties,
      ...runtimeProperties(),
      schema_version: 2,
      app_version: import.meta.env.VITE_APP_VERSION || 'unknown',
      analytics_environment: import.meta.env.VITE_TELEMETRY_VALIDATION === 'true' ? 'validation' : import.meta.env.DEV ? 'development' : 'production',
      runtime: '__TAURI_INTERNALS__' in window ? 'desktop' : 'web',
      entrypoint: 'ui',
      app_locale: typeof document !== 'undefined' ? document.documentElement.lang : 'unknown',
      system_locale: typeof navigator !== 'undefined' ? navigator.language : 'unknown',
    }) !== undefined
  } catch { return false }
}

/** 트래킹이 활성화되어 있는지(key가 설정되어 있고 사용자가 끄지 않음). */
export function isAnalyticsEnabled(): boolean {
  if (!POSTHOG_KEY) return false
  if (preferenceOverride !== undefined) return preferenceOverride
  try {
    return localStorage.getItem(OPT_OUT_STORAGE_KEY) !== 'true'
  } catch {
    // an unreadable preference keeps SDK init, capture, flags and identity OFF.
    return false
  }
}

/**
 * PostHog를 초기화한다. 앱 시작 시 한 번 호출해야 한다.
 * key가 없으면 바로 반환하며 네트워크 요청을 하지 않는다.
 */
export function initAnalytics(): void {
  if (initialized) return
  // P2: sync the persisted preference (on or off) once the backend is ready.
  publishConsent()
  if (!POSTHOG_KEY) {
    if (import.meta.env.DEV) {
      console.info('[analytics] VITE_PUBLIC_POSTHOG_KEY 가 없어 이벤트 수집을 끔')
    }
    return
  }
  if (!isAnalyticsEnabled()) return

  try {
    const id = nativeRuntime().distinct_id
    posthog.init(POSTHOG_KEY, {
    api_host: POSTHOG_HOST,
    // 데스크톱 앱은 file:// / 사용자 지정 프로토콜로 로드되어 cookie를 믿을 수 없으므로, 익명 ID는 localStorage에 일괄 저장한다
    persistence: 'localStorage',
    ...(id && ANONYMOUS_ID.test(id) ? { bootstrap: { distinctID: id, isIdentifiedID: false } } : {}),
    // 로그인 전에는 person profile을 만들지 않아 익명을 유지하고, 로그인 후 identify로 연결한다(ROADMAP Phase 1 참고)
    person_profiles: 'identified_only',
    // posthog-js 1.447 keeps the legacy capture defaults only when `defaults` is omitted.
    // Do not set defaults to 2025-05-24 or later: that turns capture_pageview into
    // history_change and enables newer rageclick / session-recording behavior.
    // Business events are explicit; DOM text may contain filenames or subtitles.
    autocapture: false,
    capture_performance: false,
    // 개인정보 우선: 기본적으로 화면 녹화를 하지 않는다(PostHog 쪽에서도 따로 켜야 함)
    disable_session_recording: true,
    // Flag requests exist only while analytics is on. Opt-out never initializes the SDK,
    // and turning analytics off pauses any reload that was already started.
    advanced_disable_flags: false,
    // HashRouter에서는 pageview를 수동으로 보고한다(trackPageview 참고). 데스크톱 webview는 거기서 건너뛴다.
    capture_pageview: false,
    capture_pageleave: false,
    property_denylist: ['$current_url', '$referrer', '$initial_current_url', '$initial_referrer'],
    // 사용자가 이 기기에서 설정한 끄기 선호를 존중한다
    opt_out_capturing_by_default: !isAnalyticsEnabled(),
    loaded: (ph) => {
      // Runs before posthog-js issues its first flag request, so that request already carries app_version.
      applyFlagProperties(ph)
      try { ph.onFeatureFlags?.((_flags: unknown, _variants: unknown, context?: { errorsLoading?: boolean }) => markRemoteFlagsResponse(context?.errorsLoading)) } catch { /* flags are optional */ }
      publishAnonymousId()
      if (import.meta.env.DEV) ph.debug()
    },
    })
    flagsNetworkEnabled = true
    initialized = true
    watchAnonymousId()
    publishAnonymousId()
  } catch {
    initialized = false
  }
}

/**
 * 트래킹 수집 켜기/끄기(설정 페이지 스위치용). localStorage에 유지된다.
 */
export function setAnalyticsEnabled(enabled: boolean): void {
  preferenceOverride = enabled
  try {
    localStorage.setItem(OPT_OUT_STORAGE_KEY, enabled ? 'false' : 'true')
  } catch {
    /* localStorage를 쓸 수 없으면 무시 */
  }
  for (const listener of preferenceListeners) { try { listener() } catch { /* isolate observers */ } }
  publishConsent()
  if (!initialized && enabled) initAnalytics()
  if (!initialized) return
  try {
    if (enabled) {
      posthog.opt_in_capturing()
      publishAnonymousId()
      if (!flagsNetworkEnabled) enableFlagNetwork()
    } else {
      stopCapturing()
    }
  } catch { /* analytics cannot break settings */ }
}

/** Desktop shell. The marketing site does not run inside this webview. */
export function isDesktopWebview(): boolean {
  if (typeof window === 'undefined') return false
  try {
    if ('__TAURI_INTERNALS__' in window || '__TAURI__' in window) return true
    const loc = window.location
    if (!loc) return false
    return loc.protocol === 'tauri:' || loc.hostname === 'tauri.localhost'
  } catch {
    return false
  }
}

/** pageview를 한 번 보고한다(브라우저 라우트가 바뀔 때 호출). 데스크톱 webview의 HashRouter 이동은 퍼널이 아니므로 보고하지 않는다. */
export function trackPageview(path: string): void {
  if (isDesktopWebview()) return
  captureBusinessEvent('$pageview', { route: routeName(path) })
}

/** 로그인 후 신원을 연결한다(Phase 1에서 계정을 연동할 때 사용). */
export function identifyUser(
  distinctId: string,
  properties?: Record<string, unknown>,
): void {
  if (!initialized) return
  posthog.identify(distinctId, properties)
}

/** 로그아웃 시 익명 신원을 초기화한다. */
export function resetUser(): void {
  if (!initialized) return
  posthog.reset()
  publishedDistinctId = ''
  syncSentryUser(null)
  publishAnonymousId()
}

export { posthog }

/**
 * 앱 생명주기 트래킹 + 전역 속성(super properties).
 *
 * - 전역 속성: app_version / os / arch / locale. 등록하면 모든 이벤트에 자동으로 붙어,
 *   "버전 / 시스템 / 아키텍처" 단위로 나눠 분석하기 쉽다("특정 버전이 특정 시스템에서 실패율이 높다" 등을 조사).
 * - 생명주기 이벤트:
 *   - app_installed: 이 기기에서의 첫 실행(= 설치 수 대용 지표)
 *   - app_opened: 실행할 때마다(PostHog가 이를 바탕으로 DAU / 리텐션을 자동 계산)
 *   - app_updated: 버전 번호가 지난번과 달라짐
 */
import { getVersion } from '@tauri-apps/api/app'
import { posthog, captureBusinessEvent, isAnalyticsEnabled } from './posthog'
import { runtimeProperties } from './runtime'

export interface HardwareTier {
  ram_tier: '<=8gb' | '16gb' | '32gb+' | 'unknown'
  gpu_tier: 'apple_silicon' | 'discrete' | 'integrated' | 'cpu_only' | 'unknown'
  low_spec: boolean
}

const INSTALL_FLAG_KEY = 'autoclip.analytics.installed'
const LAST_VERSION_KEY = 'autoclip.analytics.lastVersion'
const SESSION_COUNT_KEY = 'autoclip.analytics.sessionCount'

async function getAppVersion(): Promise<string> {
  try {
    return await getVersion()
  } catch {
    // Tauri 환경이 아니면(예: 브라우저에서 vite dev 실행) 버전을 가져올 수 없다
    return import.meta.env.VITE_APP_VERSION || 'unknown'
  }
}

function readInt(key: string): number {
  try {
    return parseInt(localStorage.getItem(key) || '0', 10) || 0
  } catch {
    return 0
  }
}

function safeSet(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* ignore */
  }
}

function readWindowHardwareTier(): HardwareTier | null {
  if (typeof window === 'undefined') return null
  return ((window as unknown as { __AUTOCLIP_HARDWARE_TIER__?: HardwareTier | null }).__AUTOCLIP_HARDWARE_TIER__) || null
}

function applyHardwareSuperProperties(hardware?: HardwareTier | null): void {
  if (!hardware || !isAnalyticsEnabled() || typeof posthog?.register !== 'function') return
  try {
    posthog.register({
      ram_tier: hardware.ram_tier,
      gpu_tier: hardware.gpu_tier,
      low_spec: Boolean(hardware.low_spec),
    })
  } catch { /* ignore */ }
}

if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
  window.addEventListener('autoclip:hardware-tier', (event: Event) => {
    applyHardwareSuperProperties((event as CustomEvent<HardwareTier | null>).detail)
  })
}

export interface RuntimeInfo { version: string; os: string; arch: string; locale: string }
let runtimeInfo: RuntimeInfo = { version: import.meta.env.VITE_APP_VERSION || 'unknown', ...runtimeProperties(), locale: typeof navigator !== 'undefined' ? navigator.language : '' }

/** 시작 후 캐시해 둔 실행 환경(버전 / 시스템 / 아키텍처). 피드백 등에서 재사용하며, 트래킹 활성화 여부와 무관하다. */
export function getRuntimeInfo(): RuntimeInfo {
  return { ...runtimeInfo, locale: document.documentElement.lang || runtimeInfo.locale }
}

/**
 * 전역 속성을 등록하고 시작 관련 생명주기 이벤트를 보고한다.
 * initAnalytics() 다음에 한 번 호출한다. posthog가 초기화되지 않았으면 실행 환경만 캐시한다.
 */
export async function trackLaunch(): Promise<void> {
  const appVersion = await getAppVersion()
  const { os, arch } = runtimeProperties()
  const locale = document.documentElement.lang || navigator.language
  runtimeInfo = { version: appVersion, os, arch, locale }

  if (!isAnalyticsEnabled() || typeof posthog?.register !== 'function') return

  // 전역 속성: 이후 모든 이벤트에 자동으로 첨부된다
  const cachedHardwareTier = readWindowHardwareTier()
  try {
    posthog.register({
      app_version: appVersion,
      os,
      arch,
      app_locale: locale,
      analytics_environment: import.meta.env.DEV ? 'development' : 'production',
      ...(cachedHardwareTier ? {
        ram_tier: cachedHardwareTier.ram_tier,
        gpu_tier: cachedHardwareTier.gpu_tier,
        low_spec: Boolean(cachedHardwareTier.low_spec),
      } : {}),
    })
  } catch { return }

  // 세션 카운트
  const sessionCount = readInt(SESSION_COUNT_KEY) + 1
  safeSet(SESSION_COUNT_KEY, String(sessionCount))

  // 최초 설치
  let isInstalled = false
  try {
    isInstalled = localStorage.getItem(INSTALL_FLAG_KEY) === 'true'
  } catch {
    /* ignore */
  }
  if (!isInstalled) {
    if (captureBusinessEvent('app_installed', { app_version: appVersion, os, arch })) safeSet(INSTALL_FLAG_KEY, 'true')
  }

  // 버전 업데이트
  let lastVersion: string | null = null
  try {
    lastVersion = localStorage.getItem(LAST_VERSION_KEY)
  } catch {
    /* ignore */
  }
  if (lastVersion && lastVersion !== appVersion) {
    captureBusinessEvent('app_updated', { from_version: lastVersion, to_version: appVersion })
  }
  safeSet(LAST_VERSION_KEY, appVersion)

  // 실행할 때마다
  captureBusinessEvent('app_opened', { app_version: appVersion, session_number: sessionCount })
}

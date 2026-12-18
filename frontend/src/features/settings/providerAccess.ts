import { t } from '../../i18n'
import {
  hintKeyForUpstreamError,
  hostnameOfBaseUrl,
  UPSTREAM_ERROR_TYPES,
} from '../../analytics/successRateContract'
import { PROVIDERS, type ProviderKey } from './providers'
import { getCatalog } from './providerPresets'
import { cleanupBaseUrl, normalizeProviderUrl } from './providerUrl'

const catalog = getCatalog()
export const ADDRESS_LOCKED = Object.values(catalog.providers).filter(row => row.locked && row.base_url).map(row => row.id)

export const VALIDATION_ERROR_TYPES = UPSTREAM_ERROR_TYPES
export type ValidationErrorType = (typeof VALIDATION_ERROR_TYPES)[number]
export type ValidationStatus = 'ok' | 'failed' | 'unchecked' | 'transient'

export interface ValidationResult {
  success?: boolean
  ok?: boolean
  result?: 'ok' | 'failed' | 'success' | 'transient'
  error_type?: string
  hint_key?: string
  key_hint?: string | null
  normalized_base_url?: string
  base_url_host?: string
  models?: string[]
  recommended?: Record<string, string[]>
  truncated?: boolean
  message_key?: string
  /** Non-blocking. Set when a custom/local list succeeded but the chosen name is absent. */
  warning?: string
  /** 1.5.7 telemetry: closed-set connection-test code and integer upstream status. */
  error_code?: string
  http_status?: number | null
  config_source?: 'preset' | 'customized'
  /** F2: quick chat probe or full trial run. */
  probe_kind?: 'quick' | 'trial'
  trial_context_ok?: boolean | null
  trial_rate_limited?: boolean | null
  trial_json_ok?: boolean | null
  trial_avg_ms?: number | null
  trial_estimate_requests?: number | null
  trial_estimate_minutes?: number | null
  trial_passed?: boolean | null
  trial_failure_reason?: string | null
  trial_failure_status?: number | null
  validated_model?: string
}

const KEY_HINTS: Array<[RegExp, ProviderKey]> = [
  [/^AIza/, 'gemini'],
  [/^AQ\./, 'gemini'],
  [/^xai-/, 'grok'],
  [/^sk-proj-/, 'openai'],
  [/^sk-svcacct-/, 'openai'],
  [/^sk-or-/, 'compatible'],
  [/^sk-ant-/, 'compatible'],
]

const CONSOLE_COPY = '콘솔이나 공식 사이트 주소이지 모델 API가 아닙니다. 해당 제공업체를 고르거나 ‘사용자 지정 호환’에 /v1이 포함된 엔드포인트를 입력하세요.'
export const VISION_UNSUPPORTED = 'vision_unsupported'
export const VISION_HINT_KEY = '화면 이해에 쓰는 모델은 이미지를 볼 수 없습니다. 설정은 저장되지만 생성 시작 전에 막힙니다. ‘설정 → 서비스 제공자 및 모델’에서 이미지를 볼 수 있는 모델로 바꾸세요.'
export const VISION_BLOCK_MESSAGE = '화면 이해에 쓰는 모델은 이미지를 볼 수 없습니다. ‘설정 → 서비스 제공자 및 모델’에서 이미지를 볼 수 있는 모델로 바꾼 뒤 생성하세요.'
export const IMAGE_MODEL_IN_ANALYSIS = 'image_model_in_analysis'
export const JSON_INCOMPATIBLE = 'json_incompatible'
export const JSON_INCOMPATIBLE_HINT = '이 모델은 구조화된 JSON을 안정적으로 반환하지 못했습니다. 생성 전에 추천 모델로 전환해 주세요.'

/** Locked presets still show the official default and allow overrides (接口地址). */
export const canEditAddress = (key?: string) => {
  if (!key) return false
  if (key === 'compatible') return true
  const preset = catalog.providers[key]
  if (!preset) return false
  if (preset.protocol === 'local' && !preset.base_url) return false
  return true
}

export function hintProviderForKey(apiKey?: string | null): ProviderKey | null {
  const key = (apiKey || '').trim()
  for (const [pattern, provider] of KEY_HINTS) {
    if (pattern.test(key)) return provider
  }
  return null
}

export function isConsoleHost(host?: string) {
  const value = (host || '').toLowerCase().replace(/^\.+|\.+$/g, '')
  if (!value) return false
  const current = getCatalog()
  // Match the backend: catalog API and accepted legacy hosts take precedence.
  for (const preset of Object.values(current.providers)) {
    if (preset.accepted_hosts.includes(value)) return false
    try { if (new URL(preset.base_url).hostname.toLowerCase() === value) return false } catch { /* No API host. */ }
  }
  return current.console_hosts.includes(value) || current.console_suffixes.some(suffix => value.endsWith(suffix))
}

export function normalizeCompatibleUrl(raw: string, provider = 'compatible'): { url: string; warnings: string[] } {
  const warnings: string[] = []
  const cleaned = cleanupBaseUrl(raw)
  if (!cleaned) return { url: '', warnings }
  let host = ''
  try { host = new URL(cleaned).hostname.toLowerCase() } catch { return { url: cleaned, warnings } }
  if (isConsoleHost(host)) return { url: cleaned, warnings: ['console_host'] }
  return normalizeProviderUrl(cleaned, provider)
}

export function telemetryHost(url?: string) {
  return hostnameOfBaseUrl(url) || 'unknown'
}

const SETTINGS_INVALID_KEY_COPY = 'settings.providers.invalid_key_inline'
const LEGACY_SETTINGS_REDIRECT_KEYS = ['API Key 无效或已过期，请到设置里更新后再试', 'API 키가 잘못되었거나 만료되었습니다. 설정에서 업데이트한 뒤 다시 시도하세요.']

export function validationCopy(errorType?: string, hintKey?: string) {
  if (errorType === 'console_host') return t(CONSOLE_COPY)
  if (errorType === VISION_UNSUPPORTED) return t(hintKey || VISION_HINT_KEY)
  if (errorType === IMAGE_MODEL_IN_ANALYSIS) return t(hintKey || '이 모델은 표지용 이미지 모델이며 분석에는 쓸 수 없습니다.')
  if (errorType === JSON_INCOMPATIBLE) return t(hintKey || JSON_INCOMPATIBLE_HINT)
  if (errorType === 'invalid_key' && (!hintKey || LEGACY_SETTINGS_REDIRECT_KEYS.includes(hintKey))) {
    return t(SETTINGS_INVALID_KEY_COPY)
  }
  return t(hintKey || hintKeyForUpstreamError(errorType || 'unknown'))
}

export function keyHintCopy(hint: ProviderKey) {
  return t('이 키는 {{name}} 것으로 보입니다. 선택한 제공업체를 유지하며 자동으로 바꾸지 않습니다.', { name: PROVIDERS[hint]?.name || hint })
}

export function sponsorKeyLink(provider?: string): { label: string; href: string } | null {
  if (provider === 'api88') return { label: t('88API에서 키 받기'), href: PROVIDERS.api88.keyUrl }
  if (provider === 'apimart') return { label: t('APIMart 키 받기'), href: PROVIDERS.apimart.keyUrl }
  return null
}

export function passed(result?: ValidationResult | null) {
  return !!(result && (result.success || result.ok || result.result === 'ok' || result.result === 'success'))
}

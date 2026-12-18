import { ADD_PROVIDER_HINT, QUOTA_RETRY_CHECK_BALANCE, SETTINGS_DESTINATION, TRANSCRIPTION_SETTINGS_DESTINATION, failureStep, pageFailureText, settingsDestination, type FailureStep, type PageFailureInfo } from './failureAction'
import { WHISPER_GATE_CODES } from './failureAction'
import { INSTALL_TRANSCRIPTION_LABEL } from './failureAction'
import { USER_MESSAGES } from '../../analytics/failureCodes'
import { ingestConnectionCopy } from '../../utils/llmFailure'
import { readableFailure } from './failureAction'
import { weakLocalTimelineFailure } from '../../utils/timelineFailure'

/** Sentence written for JobDurationExceeded. Old rows keep error_code timeout; only this exact sentence counts. */
export const JOB_BUDGET_REASON = '이번 제작이 시간 제한을 넘어 중지되었습니다. 다시 시도하세요. 서비스가 계속 느리면 더 빠른 모델로 바꿔 보세요.'
const LEGACY_JOB_BUDGET_REASON = '这次制作已超过时间上限，已停止。请重试；服务商一直很慢时可以换一个更快的模型。'
export const JOB_BUDGET_CODE = 'job_budget'
export const FAILURE_STATUS = '제작이 완료되지 않았습니다'
export const NO_RESULT_OUTCOME = '이번에는 쓸 수 있는 결과가 없습니다'
export const KEPT_RESULT_OUTCOME = '완성 영상 {{count}}개를 남겨 두었습니다'
export const TECHNICAL_COUNT = '이번에는 모델 요청 {{requests}}회를 기록했고, 그중 {{successes}}회가 성공했습니다. 요금이 아닙니다.'

const PLACEHOLDER_CODES = new Set(['validation', 'multiple', 'unknown', ''])
const EMPTY_VARIANT = '没有自动生成的成片，可选择备选片段继续生成'
const SOURCE_CODES = new Set(['source_unreadable', 'source_too_short', 'source_no_audio', 'source_not_found', 'source_unsupported', 'file_locked'])

export type PrimaryKind = 'retry' | 'retry_production' | 'view_results' | 'settings' | 'install_transcription' | 'change_video' | 'browser' | 'switch_model' | 'quota_check'

export type PrimaryAction = {
  id: PrimaryKind
  label: string
  destination?: string
}

export type FailureView = {
  status: string
  step: FailureStep | null
  reason: string
  /** One short sentence for the project card. The full reason stays on the diagnose panel. */
  brief: string
  briefValues?: { candidates: string; seconds: string }
  outcome: string
  primary: PrimaryAction | null
  recovery: PrimaryAction
  technical: { requests: number | null; successes: number | null } | null
}

export type PresentInput = {
  error?: string | null
  error_code?: string | null
  upstream_error_type?: string | null
  failure_stage?: string | null
  phase?: string | null
  preservedCount?: number | null
  connectionCount?: number | null
  llm_calls?: number | null
  billable_calls_before_failure?: number | null
  quotaUnlocked?: boolean
  secondary_error_codes?: readonly string[] | null
  secondary_upstream_error_types?: readonly string[] | null
  secondary_failure_stages?: readonly string[] | null
}

type CauseRecord = {
  error?: string | null
  error_code?: string | null
  failure_stage?: string | null
  upstream_error_type?: string | null
  phase?: string | null
  llm_calls?: number | null
  billable_calls_before_failure?: number | null
  secondary_error_codes?: readonly string[] | null
  secondary_upstream_error_types?: readonly string[] | null
  secondary_failure_stages?: readonly string[] | null
}

export function isKnownBudgetFailure(code?: string | null, error?: string | null): boolean {
  if (code === JOB_BUDGET_CODE) return true
  const text = (error || '').trim()
  if (!text) return false
  return [JOB_BUDGET_REASON, LEGACY_JOB_BUDGET_REASON].some(reason => text === reason || (text.endsWith(`：${reason}`) && text.length <= reason.length + 16))
}

function specific(record?: CauseRecord | null): boolean {
  if (!record) return false
  const code = record.error_code || ''
  if (!code || PLACEHOLDER_CODES.has(code)) return false
  if ((record.error || '') === EMPTY_VARIANT) return false
  return true
}

/** Analysis wins when generation is only the empty-output placeholder. Receipt, when present, wins over both. */
export function resolveFailureCause(input: {
  analysis?: CauseRecord | null
  generation?: CauseRecord | null
  receipt?: CauseRecord | null
}): CauseRecord {
  const analysis = input.analysis || null
  const generation = input.generation || null
  const receipt = input.receipt || null
  let chosen: CauseRecord = {}
  if (specific(analysis) && !specific(generation)) chosen = { ...analysis }
  else if (specific(generation) && !specific(analysis)) chosen = { ...generation }
  else if (specific(analysis) && specific(generation) && analysis?.error_code !== generation?.error_code) chosen = { ...analysis }
  else if (generation?.error || generation?.error_code) chosen = { ...generation }
  else chosen = { ...(analysis || {}) }
  // The chosen record's own stage. Do not replace it with the other record's stage.
  if (receipt?.error_code) {
    chosen = {
      ...chosen,
      error_code: receipt.error_code,
      failure_stage: receipt.failure_stage || chosen.failure_stage,
      upstream_error_type: receipt.upstream_error_type || chosen.upstream_error_type,
      secondary_error_codes: receipt.secondary_error_codes,
      secondary_upstream_error_types: receipt.secondary_upstream_error_types,
      secondary_failure_stages: receipt.secondary_failure_stages,
    }
  }
  if (!chosen.phase && analysis?.phase) chosen = { ...chosen, phase: analysis.phase }
  const requests = [analysis?.llm_calls, generation?.llm_calls].map(value => Number(value)).filter(value => Number.isFinite(value) && value > 0)
  const successes = [analysis?.billable_calls_before_failure, generation?.billable_calls_before_failure].map(value => Number(value)).filter(value => Number.isFinite(value) && value >= 0)
  if (requests.length) chosen.llm_calls = Math.max(...requests)
  if (successes.length) chosen.billable_calls_before_failure = Math.max(...successes)
  return chosen
}

function fixableSecondary(input: PresentInput): PrimaryAction | null {
  const codes = input.secondary_error_codes || []
  const upstreams = input.secondary_upstream_error_types || []
  const stages = input.secondary_failure_stages || []
  for (let i = 0; i < codes.length; i += 1) {
    const code = codes[i] || ''
    const upstream = upstreams[i] || ''
    const stage = stages[i] || input.failure_stage
    if (upstream === 'insufficient_quota' || code === 'insufficient_quota') {
      return { id: 'quota_check', label: QUOTA_RETRY_CHECK_BALANCE, destination: settingsDestination(stage) }
    }
    if (code === 'authentication' || code === 'invalid_key' || code === 'llm_auth_invalid' || code === 'llm_not_configured' || code === 'permission_denied' || upstream === 'invalid_key' || upstream === 'permission_denied') {
      return { id: 'settings', label: '去设置', destination: settingsDestination(stage) }
    }
  }
  return null
}

const CARD_BRIEFS = {
  timeout: '응답 시간이 초과되었습니다. 다시 시도할 수 있습니다.',
  job_budget: '제작 시간이 너무 길어 멈췄습니다.',
  connection: '네트워크가 끊겼습니다. 다시 시도할 수 있습니다.',
  download: '다운로드 중에 네트워크가 끊겼습니다.',
  service_restarted: '앱이 다시 시작되어 이번 제작이 중단되었습니다.',
  insufficient_quota: '사용 한도를 모두 썼습니다. 잔액을 확인해 주세요.',
  rate_limited: '요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.',
  auth: '키 또는 권한에 문제가 있습니다. 설정에서 확인해 주세요.',
  llm_not_configured: '모델이 아직 준비되지 않았습니다. 설정에서 확인해 주세요.',
  duration: '후보 구간 {{candidates}}개 모두 {{seconds}}초보다 짧습니다. 한 주제를 끊김 없이 끝까지 다룬 영상을 사용해 보세요.',
  interrupted: '제작이 중단되었습니다. 다시 시도할 수 있습니다.',
  timeline: '현재 모델이 타임라인을 만들지 못했습니다.',
  unknown: '이번엔 끝내지 못했습니다. 다시 시도할 수 있습니다.',
} as const

const AUTH_CODES = new Set(['authentication', 'invalid_key', 'llm_auth_invalid', 'permission_denied'])
// Only interpolate the two numbers emitted by timeline_failure_from_report.
const MINIMUM_DURATION = /时间线提取为空：([0-9]+) 个有效候选在字幕边界校正后均未达到最短时长（([0-9]+(?:\.[0-9]+)?) 秒）|타임라인 추출 결과가 비어 있습니다: 유효한 후보 ([0-9]+)개가 자막 경계 보정 후 모두 최소 길이\(([0-9]+(?:\.[0-9]+)?)초\)에 미치지 못했습니다\./
const MODEL_FILE_MISSING = '음성 인식 모델 파일이 없거나 불완전합니다. 다시 다운로드하세요.'

/** Card sentence. A long vendor message never becomes the card text, even when it has no line break. */
export function briefReason(input: PresentInput): string {
  if (weakLocalTimelineFailure(input.error, input.error_code)) return CARD_BRIEFS.timeline
  if (isKnownBudgetFailure(input.error_code, input.error)) return CARD_BRIEFS.job_budget
  const code = input.error_code || ''
  const upstream = input.upstream_error_type || ''
  const stage = input.failure_stage || ''
  if ((code === 'connection' || upstream === 'connection' || upstream === 'timeout' || code === 'timeout') && (stage === 'ingest' || stage === 'download')) {
    return CARD_BRIEFS.download
  }
  if (code === 'insufficient_quota' || upstream === 'insufficient_quota') return CARD_BRIEFS.insufficient_quota
  if (AUTH_CODES.has(code) || AUTH_CODES.has(upstream) || upstream === 'invalid_key') return CARD_BRIEFS.auth
  if (code === 'llm_not_configured') return CARD_BRIEFS.llm_not_configured
  if (code === 'timeout' || upstream === 'timeout') return CARD_BRIEFS.timeout
  if (code === 'connection' || upstream === 'connection') return CARD_BRIEFS.connection
  if (code === 'service_restarted' || upstream === 'service_restarted') return CARD_BRIEFS.service_restarted
  if (code === 'rate_limited' || upstream === 'rate_limited') return CARD_BRIEFS.rate_limited
  if (code === 'whisper_model_missing' || code === 'whisper_model_failed'
      || (!code && (input.error === 'Whisper 模型文件缺失或不完整。' || !!input.error?.startsWith('Whisper 모델 파일이 없거나 불완전합니다')))) return MODEL_FILE_MISSING
  if (upstream && upstream !== 'unknown' && USER_MESSAGES[upstream]) return USER_MESSAGES[upstream]
  if (code === 'unexpected') return CARD_BRIEFS.interrupted
  if (code && code !== 'unknown' && USER_MESSAGES[code]) return USER_MESSAGES[code]
  const stored = input.error?.trim()
  return stored && Object.values(USER_MESSAGES).includes(stored) ? stored : CARD_BRIEFS.unknown
}

function reasonFor(input: PresentInput): string {
  if (weakLocalTimelineFailure(input.error, input.error_code)) return '현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다.'
  if (isKnownBudgetFailure(input.error_code, input.error)) return JOB_BUDGET_REASON
  const ingest = ingestConnectionCopy(input.error_code, input.upstream_error_type, input.failure_stage)
  if (ingest) return ingest
  const text = pageFailureText({
    error: input.error,
    error_code: input.error_code,
    upstream_error_type: input.upstream_error_type,
    failure_stage: input.failure_stage,
  }).trim()
  if (!text || text === '错误' || text === '失败' || text === '오류' || text === '실패' || text === '처리 실패' || text === 'failure' || text === ADD_PROVIDER_HINT) {
    return readableFailure('', input.error_code, input.upstream_error_type)
  }
  const catalog = input.error_code ? USER_MESSAGES[input.error_code] : ''
  if (catalog && !/[\u4e00-\u9fff\uac00-\ud7a3]/.test(text)) return catalog
  return text
}

function primaryFor(input: PresentInput): PrimaryAction {
  if (weakLocalTimelineFailure(input.error, input.error_code)) {
    return { id: 'settings', label: '去配置模型', destination: '/settings?section=analysis' }
  }
  const code = input.error_code || ''
  const upstream = input.upstream_error_type || ''
  if (isKnownBudgetFailure(code, input.error)) return { id: 'retry_production', label: '이번 제작을 다시 시도' }
  if (code === 'whisper_installing') {
    return { id: 'install_transcription', label: '전사 설정 열기', destination: TRANSCRIPTION_SETTINGS_DESTINATION }
  }
  if ((WHISPER_GATE_CODES as readonly string[]).includes(code)) {
    return { id: 'install_transcription', label: INSTALL_TRANSCRIPTION_LABEL, destination: TRANSCRIPTION_SETTINGS_DESTINATION }
  }
  if (code === 'source_blocked') return { id: 'browser', label: '로그인된 브라우저 선택' }
  if (SOURCE_CODES.has(code)) return { id: 'change_video', label: '다른 동영상 사용' }
  if (upstream === 'insufficient_quota' || code === 'insufficient_quota') {
    return { id: 'quota_check', label: QUOTA_RETRY_CHECK_BALANCE, destination: settingsDestination(input.failure_stage) }
  }
  if (code === 'llm_not_configured' || code === 'llm_auth_invalid' || code === 'invalid_key' || code === 'authentication' || code === 'bad_endpoint' || upstream === 'invalid_key' || upstream === 'permission_denied' || upstream === 'bad_endpoint') {
    return { id: 'settings', label: '去设置', destination: settingsDestination(input.failure_stage) }
  }
  const connections = Number(input.connectionCount)
  const several = Number.isFinite(connections) && connections >= 2
  const secondaryFix = fixableSecondary(input)
  if (!isKnownBudgetFailure(code, input.error) && (code === 'timeout' || upstream === 'timeout' || code === 'rate_limited' || upstream === 'rate_limited' || code === 'model_not_found' || upstream === 'model_not_found')) {
    if (secondaryFix) return secondaryFix
    if (several) return { id: 'switch_model', label: '다른 모델로 다시 시도' }
    return { id: 'retry', label: '재시도' }
  }
  if (code === 'connection' && (input.failure_stage === 'ingest' || input.failure_stage === 'download')) {
    return { id: 'retry', label: '재시도' }
  }
  if (code === 'service_restarted' || code === 'unexpected' || code === 'timeline_empty' || code === 'transcription_empty') {
    return { id: 'retry_production', label: '이번 제작을 다시 시도' }
  }
  if (code === 'connection' && several) return { id: 'switch_model', label: '다른 모델로 다시 시도' }
  if (code) return { id: 'retry', label: '재시도' }
  return { id: 'retry', label: '재시도' }
}

export function presentFailure(input: PresentInput): FailureView {
  const preserved = Math.max(0, Number(input.preservedCount) || 0)
  const recovery = primaryFor(input)
  const requests = Number(input.llm_calls)
  const successes = Number(input.billable_calls_before_failure)
  const duration = (!input.error_code || ['timeline_empty', 'unexpected', 'unknown'].includes(input.error_code))
    ? MINIMUM_DURATION.exec(input.error || '') : null
  return {
    status: SOURCE_CODES.has(input.error_code || '') || input.error_code === 'source_blocked' ? '이 소스는 사용할 수 없습니다' : FAILURE_STATUS,
    step: failureStep(input.failure_stage, input.phase, input.error_code),
    reason: reasonFor(input),
    brief: duration ? CARD_BRIEFS.duration : briefReason(input),
    ...(duration && { briefValues: { candidates: duration[1] ?? duration[3], seconds: duration[2] ?? duration[4] } }),
    outcome: preserved > 0 ? KEPT_RESULT_OUTCOME : NO_RESULT_OUTCOME,
    primary: preserved > 0 ? { id: 'view_results', label: '저장된 결과 보기' } : recovery,
    recovery,
    technical: Number.isFinite(requests) && requests > 0 ? { requests, successes: Number.isFinite(successes) ? successes : null } : null,
  }
}

/** Drafts, finished variants, clips, collections, and completed exports not already represented by a variant. */
export function countPreservedResults(input: {
  drafts?: number | null
  completedVariants?: number | null
  clips?: number | null
  collections?: number | null
  completedJobs?: number | null
}): number {
  return [input.drafts, input.completedVariants, input.clips, input.collections, input.completedJobs]
    .reduce<number>((sum, value) => sum + Math.max(0, Number(value) || 0), 0)
}

export function technicalCountText(view: FailureView): string | null {
  if (!view.technical || view.technical.requests == null || view.technical.successes == null) return null
  return TECHNICAL_COUNT
}

export type { PageFailureInfo, FailureStep }
export { SETTINGS_DESTINATION }

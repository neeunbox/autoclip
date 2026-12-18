/** F2 trial-run result lines + estimate copy. Pure helpers for the connection card. */

export type TrialResultLike = {
  ok?: boolean
  success?: boolean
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
}

export type TrialLineTone = 'ok' | 'warn' | 'fail'

export type TrialLine = {
  key: 'context' | 'rate' | 'json'
  tone: TrialLineTone
  /** Chinese source string used as i18n key. */
  label: string
}

export function trialLines(result: TrialResultLike | null | undefined): TrialLine[] {
  // Only a successful trial probe may paint the three lights. A failed address/key/kind
  // check used to hard-code trial_*=false and still render a fake 「속도 ✓」.
  if (!result || result.probe_kind !== 'trial') return []
  if (result.ok === false || result.success === false) return []
  const contextOk = result.trial_context_ok === true
  const rateLimited = result.trial_rate_limited === true
  const jsonOk = result.trial_json_ok === true
  return [
    {
      key: 'context',
      tone: contextOk ? 'ok' : 'fail',
      label: contextOk ? '컨텍스트 ✓' : '컨텍스트 ✗',
    },
    {
      key: 'rate',
      tone: rateLimited ? 'warn' : 'ok',
      label: rateLimited ? '속도 ⚠ (속도 제한 발생 — 긴 영상은 동시성 낮추세요)' : '속도 ✓',
    },
    {
      key: 'json',
      tone: jsonOk ? 'ok' : 'fail',
      label: jsonOk ? '출력 형식 ✓' : '출력 형식 ✗',
    },
  ]
}

export function trialEstimateCopy(result: TrialResultLike | null | undefined): string {
  if (!result || result.probe_kind !== 'trial') return ''
  const n = result.trial_estimate_requests
  const m = result.trial_estimate_minutes
  if (typeof n !== 'number' || typeof m !== 'number') return ''
  // Concrete Korean string remains the i18n key fallback when templates are missing.
  return `30분 분량 소재에 요청 약 ${n}회, 약 ${m}분이 걸릴 것으로 예상됩니다`
}

export function trialEstimateParts(result: TrialResultLike | null | undefined): { n: number; m: number } | null {
  if (!result || result.probe_kind !== 'trial') return null
  const n = result.trial_estimate_requests
  const m = result.trial_estimate_minutes
  if (typeof n !== 'number' || typeof m !== 'number') return null
  return { n, m }
}

export function showTrialFailedBadge(connection: {
  trial_status?: string
  validation_status?: string
} | null | undefined): boolean {
  return connection?.trial_status === 'failed'
}

export function trialPassedOverall(result: TrialResultLike | null | undefined): boolean {
  return result?.probe_kind === 'trial' && result.trial_passed === true
}

export type TrialFailureDetail = {
  key: string
  status?: number
}

/** Closed-set explanation for why a trial run failed (never raw upstream text). */
export function trialFailureDetail(result: TrialResultLike | null | undefined): TrialFailureDetail | null {
  if (!result || result.probe_kind !== 'trial') return null
  if (result.ok === false || result.success === false) return null
  if (result.trial_passed === true) return null
  const reason = (result.trial_failure_reason || '').trim()
  const status = typeof result.trial_failure_status === 'number'
    && Number.isInteger(result.trial_failure_status)
    && result.trial_failure_status >= 400
    && result.trial_failure_status <= 599
    ? result.trial_failure_status
    : undefined
  switch (reason) {
    case 'timeout':
      return { key: '시범 실행 요청 시간이 초과되었습니다(90초). 로컬 모델은 연결을 저장한 뒤 짧은 영상으로 직접 테스트하거나 더 가벼운 모델을 사용해 보세요.' }
    case 'connection':
      return { key: '시범 실행 중 연결이 끊어졌습니다. 서비스가 실행 중인지와 네트워크/프록시 설정을 확인해 주세요.' }
    case 'context_length':
      return { key: '모델의 컨텍스트 길이가 시범 샘플을 처리하기에 부족합니다. 더 큰 컨텍스트 모델로 변경하거나 청크 크기를 줄여 주세요.' }
    case 'http_error':
      return status !== undefined
        ? { key: '제공업체가 시범 실행 요청을 거부했습니다(HTTP {{status}}). 모델 권한, 할당량 또는 엔드포인트 호환성을 확인해 주세요.', status }
        : { key: '시범 실행 요청에 실패했습니다. 모델 권한, 할당량 또는 엔드포인트 호환성을 확인해 주세요.' }
    case 'invalid_json':
      return { key: '모델이 응답했지만 요청한 유효한 JSON 형식으로 출력하지 않았습니다. 지시 따르기가 더 안정적인 모델을 권장합니다.' }
    default:
      return null
  }
}

/** 타임라인이 비어 있고 모델 연결은 이미 성공함. 「설정 → 서비스 제공자 및 모델」이나 「설정 → 기본 모델 → 음성을 자막으로」를 열지 말 것. */
export const TIMELINE_EMPTY = 'timeline_empty'

/**
  * error_code가 있으면 그것을 기준으로 함. CLI / 진행 바가 가끔 last_error 본문만 남기므로,
  * 그런 「타임라인 추출이 비어 있음…」도 알아봐야 키 누락이나 자막 없음으로 오인되지 않음.
 */
export function classifyTimelineEmpty(error?: string | null, code?: string | null): boolean {
  if (code === TIMELINE_EMPTY) return true
  const text = error || ''
  if (!text) return false
  return text.includes('时间线提取为空') || text.includes('时间线为空') || text.includes('타임라인 추출 결과가 비어') || text.includes('타임라인이 비어')
}

/** User-facing sentence. Same text as backend WEAK_LOCAL_TIMELINE_REASON. */
export const WEAK_LOCAL_TIMELINE_REASON = '현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다.'
const LEGACY_WEAK_LOCAL_TIMELINE_REASON = '当前本地模型无法返回可用时间线'
/** Stored on failures from before the short sentence. Still this failure, never shown raw. */
const LEGACY_WEAK_MARKER = '经常无法返回可用的时间线'

/** Terminal empty-interval copy, only after the backend has named a weak local model. */
export function weakLocalTimelineFailure(error?: string | null, code?: string | null): boolean {
  if (code && code !== 'invalid_response') return false
  const text = error || ''
  if ((text.includes(WEAK_LOCAL_TIMELINE_REASON) || text.includes(LEGACY_WEAK_LOCAL_TIMELINE_REASON))) return true
  return text.includes('没有有效时间区间') && text.includes(LEGACY_WEAK_MARKER)
}

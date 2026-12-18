import { USER_CAUSE_ERROR_CODES, USER_CAUSE_UPSTREAM_TYPES, USER_MESSAGES } from '../analytics/failureCodes'

/** 사용 가능한 모델 없음: 프런트가 「설정 → 서비스 제공자 및 모델」을 열고, 자체 키 안내가 담긴 문구로 바꾸는 데 사용. */
export const LLM_NOT_CONFIGURED = 'llm_not_configured'
export const LLM_AUTH_INVALID = 'llm_auth_invalid'

/** the lock-timeout notice is an i18n key in all 8 locales (backend file_lock.LOCK_TIMEOUT_MESSAGE).*/
export const STORE_LOCK_TIMEOUT = 'store_lock_timeout'
export const STORE_LOCK_TIMEOUT_TEXT = '이 컴퓨터의 프로젝트 데이터를 다른 AutoClip 프로세스가 사용 중입니다. 잠시 후 다시 시도하세요. 원본 소재는 보존됩니다.'

/** Download/ingest ``connection`` copy. The catalog ``connection`` sentence is the model-service one. */
export const INGEST_CONNECTION_REASON = '동영상 다운로드가 시간 초과되었거나 네트워크가 끊겼습니다. 네트워크를 확인한 뒤 다시 시도하거나 다른 동영상 링크로 바꾸세요.'

export function ingestConnectionCopy(code?: string | null, upstream?: string | null, stage?: string | null): string | null {
  const step = (stage || '').toLowerCase()
  if ((code === 'connection' || upstream === 'connection') && (step === 'ingest' || step === 'download')) {
    return INGEST_CONNECTION_REASON
  }
  return null
}

/** The one user-cause reason table studio 「去设置」 reads. Project cards pass upstream when they have it. */
export const USER_CAUSE_REASONS: Record<string, string> = Object.fromEntries(
  [...new Set([...USER_CAUSE_ERROR_CODES, ...USER_CAUSE_UPSTREAM_TYPES])].map(code => [code, USER_MESSAGES[code]]),
)

export function llmFailureText(error?: string | null, code?: string | null, upstream?: string | null, stage?: string | null): string {
  const ingest = ingestConnectionCopy(code, upstream, stage)
  if (ingest) return ingest
  if (code === STORE_LOCK_TIMEOUT) return STORE_LOCK_TIMEOUT_TEXT
  // 88API 403 quota used to be stored as llm_auth_invalid. The fine type, or a
  // sentence that already says 充值, must not be rewritten into 「密钥无效」.
  if (upstream === 'insufficient_quota' || (error || '').trim() === USER_MESSAGES.insufficient_quota) {
    return USER_MESSAGES.insufficient_quota
  }
  if (code === LLM_AUTH_INVALID) return USER_CAUSE_REASONS[LLM_AUTH_INVALID]
  // Coarse provider_error / unexpected still say 「无法识别」 or 「请重试」. The fine type already
  // has a sentence; use it when the stored text is that generic fallback (or empty).
  const generic = !error || error === USER_MESSAGES.provider_error || error === USER_MESSAGES.unexpected || error === USER_MESSAGES.unknown
  if (generic && upstream && upstream !== 'unknown' && USER_MESSAGES[upstream]) return USER_MESSAGES[upstream]
  return error || ''
}

/**
  * error_code가 있으면 그것을 기준으로 함. 1.3.2는 「사용 가능한 LLM 제공자 없음…API Key 누락」만 남겼으므로,
  * 그런 옛 문구도 설정으로 이동할 수 있어야 함. 점수 임계값, 자막 실패, 타임라인 비어 있음은 포함하지 않음.
 */
export function classifyLlmKeyFailure(error?: string | null, code?: string | null): boolean {
  if (code === LLM_NOT_CONFIGURED) return true
  if (code === 'timeline_empty' || code === LLM_AUTH_INVALID) return false
  const text = error || ''
  if (!text) return false
  if (text.includes('时间线提取为空') || text.includes('时间线为空') || text.includes('타임라인 추출 결과가 비어') || text.includes('타임라인이 비어')) return false
  if (text.includes('最低评分') || text.includes('최소 점수')) return false
  if (
    text.includes('没有可用的 LLM')
    || text.includes('缺少 API Key')
    || text.includes('未配置LLM')
    || text.includes('未配置 API Key')
    || text.includes('需要自备 API Key')
    || text.includes('自备密钥')
    || text.includes('사용 가능한 LLM이 없습니다')
    || text.includes('API Key가 없습니다')
    || text.includes('API Key가 설정되지 않았습니다')
    || text.includes('LLM이 설정되지 않았습니다')
    || text.includes('직접 마련한 API Key')
    || text.includes('직접 마련한 키')
  ) {
    return true
  }
  const mentionsKey = /API Key|API key|密钥|키/.test(text)
  return mentionsKey && (text.includes('连接测试失败') || text.includes('API连接测试失败') || text.includes('연결 테스트에 실패했습니다'))
}

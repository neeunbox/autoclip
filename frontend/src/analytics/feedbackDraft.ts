import { ERROR_CODE } from './failureCodes'
/**
 * 앱 내 피드백의 공개 초안.
 * 이메일은 유지보수자의 수신 기록에만 남기고, GitHub의 제목·본문·미리 채운 링크에는 넣지 않는다.
 */
export type FeedbackCategory = 'bug' | 'idea' | 'other'

export interface FeedbackDraftInput {
  feedbackId: string
  category: FeedbackCategory
  text: string
  contact?: string
  source: string
  stage?: string
  errorMessage?: string
  errorCode?: string
  unexpectedType?: string
  transcriptionProvider?: string
  transcriptionModel?: string
  version: string
  os: string
  arch: string
  llmProvider?: string
  llmModel?: string
}

export interface FeedbackDraft {
  feedbackId: string
  category: FeedbackCategory
  text: string
  contact?: string
  source: string
  stage?: string
  errorMessage?: string
  errorCode?: string
  unexpectedType?: string
  transcriptionProvider?: string
  transcriptionModel?: string
  version: string
  os: string
  arch: string
  llmProvider?: string
  llmModel?: string
  title: string
}

const SECRET = /sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|xox[baprs]-[A-Za-z0-9-]+|(?:api[_-]?key|token|secret|password|bearer)\s*[:=]\s*\S+/gi

export function safeFeedbackErrorCode(value?: string): string | undefined {
  return value && ERROR_CODE.test(value) ? value : undefined
}

export function newFeedbackId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const rand = Math.floor(Math.random() * 16)
    const value = ch === 'x' ? rand : (rand & 0x3) | 0x8
    return value.toString(16)
  })
}

export function scrubText(value: string | undefined, max = 2000): string {
  return (value || '').replace(SECRET, '[redacted]').replace(/\r\n/g, '\n').trim().slice(0, max)
}

export function buildFeedbackDraft(input: FeedbackDraftInput): FeedbackDraft {
  const text = scrubText(input.text, 2000)
  const category = input.category
  const prefix = category === 'idea' ? '[아이디어] ' : '[의견] '
  const line = text.split('\n')[0].replace(/\s+/g, ' ').trim()
  const title = (prefix + (line || '앱 내 의견')).slice(0, 120)
  const contact = scrubText(input.contact, 200)
  return {
    feedbackId: input.feedbackId,
    category,
    text,
    contact: contact || undefined,
    source: scrubText(input.source, 40),
    stage: scrubText(input.stage, 80) || undefined,
    errorMessage: scrubText(input.errorMessage, 500) || undefined,
    errorCode: safeFeedbackErrorCode(input.errorCode),
    unexpectedType: scrubText(input.unexpectedType, 40) || undefined,
    transcriptionProvider: ['whisper_local', 'sensevoice_local', 'cloud'].includes(input.transcriptionProvider || '') ? input.transcriptionProvider : undefined,
    transcriptionModel: scrubText(input.transcriptionModel, 80) || undefined,
    version: scrubText(input.version, 40),
    os: scrubText(input.os, 40),
    arch: scrubText(input.arch, 40),
    llmProvider: scrubText(input.llmProvider, 80) || undefined,
    llmModel: scrubText(input.llmModel, 80) || undefined,
    title,
  }
}

/** PostHog로 보내는 필드. 인터페이스 주소는 포함하지 않는다. 이메일은 여기에만 나타난다. */
export function captureProperties(draft: FeedbackDraft): Record<string, string | number> {
  const props: Record<string, string | number> = {
    feedback_id: draft.feedbackId,
    category: draft.category,
    text: draft.text,
    source: draft.source,
    app_version: draft.version,
    os: draft.os,
    arch: draft.arch,
    analytics_environment: 'production',
    runtime: 'desktop',
    schema_version: 2,
    $lib: 'autoclip-feedback',
  }
  if (draft.contact) props.contact = draft.contact
  if (draft.stage) props.stage = draft.stage
  if (draft.errorMessage) props.error_message = draft.errorMessage
  if (draft.errorCode) props.error_code = draft.errorCode
  if (draft.unexpectedType) props.unexpected_type = draft.unexpectedType
  if (draft.transcriptionProvider) props.transcription_provider = draft.transcriptionProvider
  if (draft.transcriptionModel) props.transcription_model = draft.transcriptionModel
  if (draft.llmProvider) props.llm_provider = draft.llmProvider
  if (draft.llmModel) props.llm_model = draft.llmModel
  return props
}

function platformLabel(os: string): string {
  if (os === 'macos') return 'macOS 데스크톱 (Apple Silicon)'
  if (os === 'windows') return 'Windows 데스크톱 (x64)'
  if (os === 'linux') return 'Docker'
  return '소스 실행 / From source'
}

function publicLines(draft: FeedbackDraft): string {
  const lines = [
    draft.text,
    '',
    `의견 번호: ${draft.feedbackId}`,
    `<!-- feedback-id:${draft.feedbackId} -->`,
    '',
    `버전: ${draft.version || '알 수 없음'}`,
    `시스템: ${draft.os || '알 수 없음'} / ${draft.arch || '알 수 없음'}`,
    `출처: ${draft.source || '알 수 없음'}`,
  ]
  if (draft.stage) lines.push(`단계: ${draft.stage}`)
  if (draft.errorCode) lines.push(`오류 코드: ${draft.errorCode}`)
  if (draft.unexpectedType) lines.push(`예외 유형: ${draft.unexpectedType}`)
  if (draft.transcriptionProvider) lines.push(`전사 모델: ${draft.transcriptionProvider}${draft.transcriptionModel ? ` / ${draft.transcriptionModel}` : ''}`)
  if (draft.llmProvider) lines.push(`모델: ${draft.llmProvider}${draft.llmModel ? ` / ${draft.llmModel}` : ''}`)
  if (draft.errorMessage) lines.push('', '오류', draft.errorMessage)
  return lines.join('\n').slice(0, 1500)
}

/** 직접 전달이 실패했을 때 여는 미리 채운 페이지. 링크에는 이메일이 없다. */
export function githubFallbackUrl(draft: FeedbackDraft): string {
  if (draft.category === 'bug') {
    const params = new URLSearchParams({
      template: 'bug_report.yml',
      title: draft.title,
      version: draft.version || 'unknown',
      model: draft.llmProvider ? `${draft.llmProvider}${draft.llmModel ? ` / ${draft.llmModel}` : ''}` : '알 수 없음',
      platform: platformLabel(draft.os),
      source: '해당 없음 / N/A',
      what: publicLines(draft),
    })
    return `https://github.com/neeunbox/autoclip-ko/issues/new?${params}`
  }
  const params = new URLSearchParams({
    category: draft.category === 'idea' ? 'ideas' : 'q-a',
    title: draft.title,
    body: publicLines(draft),
  })
  return `https://github.com/neeunbox/autoclip-ko/discussions/new?${params}`
}

/**
 * 앱 내 피드백(PostHog Surveys).
 *
 * 목표: 사용자가 앱을 떠나거나 GitHub에 가입하지 않고도 "어디가 잘못됐는지 / 무엇을 원하는지"를 보낼 수 있게 하고,
 * 원인 파악에 필요한 맥락(버전 / 시스템 / 아키텍처 / LLM provider & 모델 / 실패 단계와 오류)을 자동으로 함께 보낸다.
 *
 * 구현 요점:
 * - 피드백은 `feedback_submitted` 이벤트로 PostHog에 들어간다(Survey 설정 여부와 관계없이 전송).
 * - PostHog 프로젝트에 FEEDBACK_SURVEY_NAME(또는 env로 지정한 id)이라는 Survey(API형 / UI 없음)가 있으면,
 *   PostHog 규약에 따라 `survey shown` / `survey sent` / `survey dismissed` 도 함께 보낸다.
 *   그러면 결과가 PostHog → Surveys의 응답 패널에 나타나 주간 보고서에서도 바로 읽을 수 있다.
 * - 버전 / 시스템 / 아키텍처는 lifecycle.ts에서 등록한 super properties로 자동 첨부된다. 여기서는 추가로 명시적으로 기록해,
 *   Surveys 패널에서 `$survey_response*` 만 볼 때 맥락이 빠지지 않게 한다.
 * - 「보내기」를 누르면 익명 통계 스위치와 상관없이 전송한다. 이벤트가 PostHog에 들어가면 수신 작업이 GitHub에 기록한다.
 *   장애는 Issue, 아이디어는 Ideas, 그 외는 Q&A로 올린다. 이메일은 공개 글에 넣지 않는다.
 * - 설정이 없거나 네트워크가 실패하면 미리 채워진 GitHub 페이지를 열어 사용자가 다시 제출하게 한다.
 */
import { posthog, isAnalyticsEnabled, POSTHOG_HOST, POSTHOG_KEY } from './posthog'
import { settingsApi } from '../services/api'
import { modelSettingsApi } from '../features/settings/modelSettingsApi'
import { getRuntimeInfo } from './lifecycle'
import {
  buildFeedbackDraft,
  captureProperties,
  githubFallbackUrl,
  newFeedbackId,
  type FeedbackCategory,
  type FeedbackDraft,
} from './feedbackDraft'

export const FEEDBACK_SURVEY_NAME = 'AutoClip 앱 내 의견'
export const FEEDBACK_ISSUES_URL = 'https://github.com/neeunbox/autoclip-ko/issues/new/choose'
export const FEEDBACK_DISCUSSIONS_URL = 'https://github.com/neeunbox/autoclip-ko/discussions'

const SURVEY_ID_ENV = import.meta.env.VITE_PUBLIC_POSTHOG_FEEDBACK_SURVEY_ID as string | undefined

export type { FeedbackCategory }
export type FeedbackSource = 'settings' | 'failure' | 'detail'

export interface FeedbackContext {
  source: FeedbackSource
  /** 실패 상태일 때 함께 전달 */
  stage?: string
  error_message?: string
  error_code?: string
  /** 1.5.9 2C: whitelist enum only when error_code=unexpected */
  unexpected_type?: string
  project_id?: string
  /** 설정 페이지 / 실패 상태 모두 가능한 한 채워 넣는다 */
  llm_provider?: string
  llm_model?: string
  llm_base_url?: string
  transcription_provider?: string
  transcription_model?: string
}

interface SurveyLike {
  id: string
  name: string
  type?: string
  questions?: Array<{ id?: string; type?: string; question?: string }>
}

let cachedSurvey: SurveyLike | null | undefined

/** 피드백 수집용 Survey를 찾는다. 없으면 null을 반환한다(feedback_submitted 전송에는 영향 없음). */
export function resolveFeedbackSurvey(): Promise<SurveyLike | null> {
  if (cachedSurvey !== undefined) return Promise.resolve(cachedSurvey)
  return new Promise((resolve) => {
    if (typeof posthog?.getSurveys !== 'function' || !isAnalyticsEnabled()) {
      cachedSurvey = null
      return resolve(null)
    }
    try {
      posthog.getSurveys((surveys: unknown) => {
        const list = (Array.isArray(surveys) ? surveys : []) as SurveyLike[]
        const found =
          list.find((s) => SURVEY_ID_ENV && s.id === SURVEY_ID_ENV) ||
          list.find((s) => s.name === FEEDBACK_SURVEY_NAME) ||
          null
        cachedSurvey = found
        resolve(found)
      }, false)
    } catch {
      cachedSurvey = null
      resolve(null)
    }
  })
}

/** 현재 LLM provider / 모델을 읽어 피드백 맥락에 추가한다. 백엔드에 접근할 수 없으면 조용히 무시한다. */
export async function collectLlmContext(): Promise<Pick<FeedbackContext, 'llm_provider' | 'llm_model' | 'llm_base_url' | 'transcription_provider' | 'transcription_model'>> {
  const [provider, models] = await Promise.allSettled([settingsApi.getCurrentProvider(), modelSettingsApi.get()])
  const p = provider.status === 'fulfilled' ? provider.value : null
  const transcription = models.status === 'fulfilled' ? models.value.transcription : null
  return {
      llm_provider: p?.provider,
      llm_model: p?.model,
      llm_base_url: p?.base_url || undefined,
      transcription_provider: transcription?.provider,
      transcription_model: transcription?.model,
  }
}

export function trackFeedbackOpened(ctx: FeedbackContext, survey: SurveyLike | null): void {
  if (typeof posthog?.capture !== 'function') return
  posthog.capture('feedback_opened', { source: ctx.source, stage: ctx.stage })
  if (survey) posthog.capture('survey shown', { $survey_id: survey.id, $survey_name: survey.name })
}

export function trackFeedbackDismissed(ctx: FeedbackContext, survey: SurveyLike | null): void {
  if (typeof posthog?.capture !== 'function') return
  posthog.capture('feedback_dismissed', { source: ctx.source })
  if (survey) posthog.capture('survey dismissed', { $survey_id: survey.id, $survey_name: survey.name })
}

export interface FeedbackPayload {
  category: FeedbackCategory
  text: string
  contact?: string
  context: FeedbackContext
}

export interface FeedbackDelivery {
  ok: boolean
  fallbackUrl: string
}

function feedbackDistinctId(draft: FeedbackDraft): string {
  if (isAnalyticsEnabled()) {
    try {
      const current = posthog.get_distinct_id?.()
      if (current) return current
    } catch { /* 명시적 피드백은 그래도 전송해야 한다 */ }
  }
  return `feedback:${draft.feedbackId}`
}

/**
 * 직접 보내기는 익명 통계 스위치와 상관없다. 성공하면 이벤트가 PostHog에 들어가고, 이후 수신 작업이 GitHub에 기록한다.
 * 설정이 없거나 네트워크가 실패하면 미리 채워진 GitHub 링크를 반환하고, 호출한 쪽이 연다.
 */
export async function submitFeedback(payload: FeedbackPayload): Promise<FeedbackDelivery> {
  const runtime = getRuntimeInfo()
  const draft = buildFeedbackDraft({
    feedbackId: newFeedbackId(),
    category: payload.category,
    text: payload.text,
    contact: payload.contact,
    source: payload.context.source,
    stage: payload.context.stage,
    errorMessage: payload.context.error_message,
    errorCode: payload.context.error_code,
    unexpectedType: payload.context.unexpected_type,
    version: runtime.version,
    os: runtime.os,
    arch: runtime.arch,
    llmProvider: payload.context.llm_provider,
    llmModel: payload.context.llm_model,
    transcriptionProvider: payload.context.transcription_provider,
    transcriptionModel: payload.context.transcription_model,
  })
  const fallbackUrl = githubFallbackUrl(draft)
  if (!POSTHOG_KEY) return { ok: false, fallbackUrl }
  try {
    const response = await fetch(`${POSTHOG_HOST.replace(/\/$/, '')}/capture/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'omit',
      body: JSON.stringify({
        api_key: POSTHOG_KEY,
        event: 'feedback_submitted',
        distinct_id: feedbackDistinctId(draft),
        timestamp: new Date().toISOString(),
        properties: {
          ...captureProperties(draft),
          analytics_environment: import.meta.env.VITE_TELEMETRY_VALIDATION === 'true'
            ? 'validation'
            : import.meta.env.DEV ? 'development' : 'production',
          runtime: '__TAURI_INTERNALS__' in window ? 'desktop' : 'web',
        },
      }),
      signal: typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(8000) : undefined,
    })
    return { ok: response.ok, fallbackUrl }
  } catch {
    return { ok: false, fallbackUrl }
  }
}

import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import React, { useEffect, useMemo, useState } from 'react'
import { acToast } from '../ui/toast'
import { Btn, Dialog, Icon, Segmented } from '../ui'
import {
  FEEDBACK_DISCUSSIONS_URL,
  FEEDBACK_ISSUES_URL,
  FeedbackCategory,
  FeedbackContext,
  collectLlmContext,
  resolveFeedbackSurvey,
  submitFeedback,
  trackFeedbackDismissed,
  trackFeedbackOpened,
} from '../analytics/feedback'
import { getRuntimeInfo } from '../analytics/lifecycle'
import { openExternalLink as openExternal } from '../utils/externalLinks'

interface FeedbackDialogProps {
  open: boolean
  onClose: () => void
  context: FeedbackContext
}

/**
 * 앱 내 피드백 — 설정 페이지의 「피드백」과 프로젝트 실패 상태에서 함께 사용한다.
 * 버전 / 시스템 / 아키텍처 / LLM provider & 모델 / 실패 단계와 오류가 자동으로 첨부되므로, 사용자는 한 문장만 쓰면 된다.
 */
const FeedbackDialog: React.FC<FeedbackDialogProps> = ({ open, onClose, context }) => {
  useTranslation()
  const [category, setCategory] = useState<FeedbackCategory>(context.source === 'failure' ? 'bug' : 'idea')
  const [text, setText] = useState('')
  const [contact, setContact] = useState('')
  const [sending, setSending] = useState(false)
  const [llm, setLlm] = useState<Awaited<ReturnType<typeof collectLlmContext>>>({})
  const runtime = useMemo(() => getRuntimeInfo(), [])

  const fullContext: FeedbackContext = useMemo(() => ({ ...llm, ...context }), [llm, context])

  useEffect(() => {
    if (!open) return
    setText('')
    setContact('')
    setCategory(context.source === 'failure' ? 'bug' : 'idea')
    collectLlmContext().then(setLlm)
    resolveFeedbackSurvey().then((s) => trackFeedbackOpened(context, s))
    // Background project refreshes replace context objects. Keep the user's
    // typed report until the dialog closes or switches to another project.
  }, [open, context.source, context.project_id])

  const handleClose = () => {
    resolveFeedbackSurvey().then((s) => trackFeedbackDismissed(context, s))
    onClose()
  }

  const handleSend = async () => {
    if (text.trim().length < 4) {
      acToast.warning(t("문제를 확인할 수 있도록 조금 더 자세히 적어 주세요"))
      return
    }
    setSending(true)
    try {
      const result = await submitFeedback({ category, text: text.trim(), contact: contact.trim() || undefined, context: fullContext })
      if (result.ok) {
        acToast.success(t("받았습니다. 이 내용은 먼저 PostHog로 전달된 뒤 GitHub에 공개됩니다."))
        onClose()
      } else {
        acToast.info(t("바로 전달되지 않았습니다. 열린 GitHub 페이지에서 한 번 더 제출해 주세요."))
        void openExternal(result.fallbackUrl)
      }
    } finally {
      setSending(false)
    }
  }

  const ctxChips: string[] = [
    runtime.version !== 'unknown' ? `v${runtime.version}` : 'dev',
    `${runtime.os}/${runtime.arch}`,
  ]
  if (fullContext.llm_provider) ctxChips.push(`${fullContext.llm_provider}${fullContext.llm_model ? ` · ${fullContext.llm_model}` : ''}`)
  if (fullContext.stage) ctxChips.push(`stage: ${fullContext.stage}`)
  if (fullContext.error_code) ctxChips.push(fullContext.error_code)
  if (fullContext.transcription_provider) ctxChips.push(`${fullContext.transcription_provider}${fullContext.transcription_model ? ` · ${fullContext.transcription_model}` : ''}`)

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      title={context.source === 'failure' ? t("클립이 생성되지 않았나요? 문제를 알려 주세요.") : t("피드백")}
      description={
        context.source === 'failure'
          ? t("오류와 실행 환경은 자동 첨부됩니다. 상황을 설명해 주세요. 보내면 본문과 선택 연락처가 먼저 PostHog로 간 뒤 GitHub에 공개됩니다. 이메일은 공개되지 않습니다.")
          : t("간단히 적어 주세요. 동영상 내용과 API 키를 제외한 실행 환경이 첨부됩니다. 보내면 본문과 선택 연락처가 먼저 PostHog로 간 뒤 GitHub에 공개됩니다. 이메일은 공개되지 않습니다.")
      }
      footer={
        <>
          <div style={{ display: 'flex', gap: 4 }}>
            <Btn variant="text" size="sm" onClick={() => openExternal(category === 'bug' ? FEEDBACK_ISSUES_URL : FEEDBACK_DISCUSSIONS_URL)}>GitHub <Icon.External size={12} /></Btn>
          </div>
          <div className="right">
            <Btn size="sm" onClick={handleClose}>{t("취소")}</Btn>
            <Btn variant="cta" size="sm" style={{ height: 32, fontSize: 13, padding: '0 16px' }} loading={sending} onClick={handleSend}>{t("보내기")}</Btn>
          </div>
        </>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <Segmented
          size="sm"
          ariaLabel={t("피드백 유형")}
          value={category}
          onChange={setCategory}
          options={[
            { value: 'bug', label: t("出问题了") },
            { value: 'idea', label: t("기능 요청") },
            { value: 'other', label: t("기타") },
          ]}
        />
        <textarea
          className="ac-input ac-textarea"
          autoFocus
          placeholder={
            category === 'bug'
              ? t("수행한 단계, 예상 결과와 실제 결과를 적어 주세요.")
              : category === 'idea'
                ? t("AutoClip에 어떤 기능을 원하시나요?")
                : t("자유롭게 의견을 남겨 주세요.")
          }
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={2000}
        />
        {fullContext.error_message && (
          <div className="ac-input ac-input--mono" style={{ height: 'auto', padding: '8px 12px', color: 'var(--ac-sub)', background: 'var(--ac-line-2)', whiteSpace: 'pre-wrap', wordBreak: 'break-all', maxHeight: 88, overflow: 'auto', fontSize: 11.5 }}>
            {fullContext.error_message}
          </div>
        )}
        <input
          className="ac-input"
          placeholder={t("연락처(선택, 이메일. PostHog로만 전달되며 공개되지 않습니다)")}
          value={contact}
          onChange={(e) => setContact(e.target.value)}
        />
        <p className="ac-note">
          {t("내용과 연락처는 개발자에게 전송되며, 답장과 GitHub Issue 작성에 사용됩니다.")}
        </p>
        <div className="ac-context" title={t("함께 전송될 정보")}>
          {ctxChips.map((c) => <span key={c}>{c}</span>)}
          <span>{t("보내면 먼저 PostHog로 간 뒤 GitHub에 공개됩니다. 이메일은 공개되지 않습니다.")}</span>
        </div>
      </div>
    </Dialog>
  )
}

export default FeedbackDialog

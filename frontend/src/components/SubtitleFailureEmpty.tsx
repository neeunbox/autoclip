import { t } from '../i18n'
import React from 'react'
import { Btn } from '../ui'
import { SubtitleFailureKind } from '../utils/subtitleFailure'

function copyFor(kind: SubtitleFailureKind): { title: string; body: string } {
  switch (kind) {
    case 'whisper_not_installed':
      return {
        title: t("로컬 전사가 설치되어 있지 않습니다"),
        body: t("이 동영상에는 자막이 없습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 받거나, .srt를 함께 다시 가져오세요."),
      }
    case 'whisper_install_failed':
      return {
        title: t("Whisper 설치가 끝나지 않았습니다"),
        body: t("이 동영상에는 자막이 없고, 지난 Whisper 설치도 성공하지 못했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 설치를 다시 시도하거나 .srt를 함께 다시 가져오세요."),
      }
    case 'transcription_empty':
      return {
        title: t("전사에서 자막을 얻지 못했습니다"),
        body: t("Whisper는 설치되어 있지만, 이 동영상에서 쓸 수 있는 음성을 인식하지 못했습니다. 또렷한 말소리가 있는지 확인한 뒤 다시 시도하거나 .srt를 함께 다시 가져오세요."),
      }
    case 'subtitle_unknown':
      return {
        title: t("분석할 자막이 없습니다"),
        body: t("이 동영상에는 자막이 없고, 로컬 전사도 결과를 만들지 못했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하거나 다시 시도하고, .srt를 함께 다시 가져올 수도 있습니다."),
      }
    default:
      return {
        title: t("처리에 실패했습니다"),
        body: t("「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper 설치와 모델 다운로드를 확인하거나, .srt를 함께 다시 가져오세요."),
      }
  }
}

/** 실패 빈 상태: 원인 한 줄, 할 수 있는 일 한 줄, 「설정 → 기본 모델 → 음성 자막 변환」을 여는 주 버튼. */
const SubtitleFailureEmpty: React.FC<{
  kind: SubtitleFailureKind
  errorMessage?: string
  onOpenSettings: () => void
}> = ({ kind, errorMessage, onOpenSettings }) => {
  const copy = copyFor(kind)
  return (
    <div className="ac-empty" style={{ marginTop: 32 }}>
      <b>{copy.title}</b>
      <span style={{ display: 'block', maxWidth: 520, margin: '6px auto 0', lineHeight: 1.5 }}>{copy.body}</span>
      {errorMessage && (
        <span className="ac-mono" style={{ display: 'block', marginTop: 10, color: 'var(--ac-muted)', wordBreak: 'break-word' }}>
          {errorMessage}
        </span>
      )}
      <div style={{ marginTop: 16 }}>
        <Btn variant="cta" size="sm" onClick={onOpenSettings}>{t(kind === 'whisper_not_installed' || kind === 'whisper_install_failed' ? '전사 설치' : '전사 설정 열기')}</Btn>
      </div>
    </div>
  )
}

export default SubtitleFailureEmpty

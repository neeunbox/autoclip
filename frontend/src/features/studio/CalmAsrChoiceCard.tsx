import { useState } from 'react'
import { t } from '../../i18n'
import { Btn } from '../../ui'
import { CLOUD_TRANSCRIPTION_DESTINATION, type CloudAsrCandidate } from './importReadiness'

export interface CalmAsrChoiceCardProps {
  busy: boolean
  cloudCandidate?: CloudAsrCandidate | null
  visionAvailable?: boolean
  hasWhisperInstall?: boolean
  hasSubtitle?: boolean
  onEnableCloud?: (candidate: CloudAsrCandidate) => Promise<void>
  onInstallLocal: () => void
  onAttachSrt: () => void
  onOpenCloudSettings: (destination: string) => void
  onSkipTranscription?: () => void
}

/**
 * On-demand Calm Premium ASR choice card shown ONLY when a user attaches a subtitle-less
 * local video or resolves a subtitle-less URL and no ready ASR is configured.
 *
 * Uses soft, warm hairline borders (no heavy solid black borders) and always offers a
 * non-blocking visual-first escape hatch when a vision-capable model is available.
 */
export default function CalmAsrChoiceCard({
  busy,
  cloudCandidate,
  visionAvailable = false,
  hasWhisperInstall = true,
  hasSubtitle = false,
  onEnableCloud,
  onInstallLocal,
  onAttachSrt,
  onOpenCloudSettings,
  onSkipTranscription,
}: CalmAsrChoiceCardProps) {
  const [enablingCloud, setEnablingCloud] = useState(false)

  const handleEnableCloud = async () => {
    if (busy || enablingCloud) return
    if (cloudCandidate && onEnableCloud) {
      setEnablingCloud(true)
      try {
        await onEnableCloud(cloudCandidate)
      } finally {
        setEnablingCloud(false)
      }
      return
    }
    onOpenCloudSettings(CLOUD_TRANSCRIPTION_DESTINATION)
  }

  return (
    <div
      className="ac-calm-asr-card"
      data-testid="calm-asr-choice-card"
      role="region"
      aria-label={t('자막 전사 방식 선택')}
      style={{
        border: '1px solid var(--ac-line, rgba(24, 24, 27, 0.10))',
        borderRadius: 12,
        background: 'var(--ac-surface-soft, rgba(250, 248, 245, 0.92))',
        padding: '14px 16px',
        marginTop: 10,
        boxShadow: '0 1px 3px rgba(24, 24, 27, 0.04)',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
        <strong style={{ fontSize: 13.5, fontWeight: 600, color: 'var(--ac-ink, #1f1f24)' }}>
          {t('자막 전사 방식 선택')}
        </strong>
        <span style={{ fontSize: 12, color: 'var(--ac-muted, #6b6b76)' }}>
          {t('자막이 없는 영상입니다. 전사 방식을 선택해 계속하세요.')}
        </span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 10 }}>
        {/* Option 1: Cloud ASR (Recommended) — soft warm hairline + subtle tonal elevation, NO black border */}
        <div
          data-testid="calm-asr-option-cloud"
          style={{
            border: '1px solid var(--ac-line-strong, rgba(161, 130, 92, 0.28))',
            borderRadius: 10,
            background: 'var(--ac-panel, rgba(255, 253, 250, 0.96))',
            padding: '11px 13px',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            gap: 8,
          }}
        >
          <div>
            <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--ac-ink, #1f1f24)' }}>
              {t('클라우드 전사 (설치 불필요 · 추천)')}
            </div>
            <div style={{ fontSize: 12, color: 'var(--ac-muted, #6b6b76)', marginTop: 3 }}>
              {cloudCandidate
                ? `${cloudCandidate.provider_name} · ${cloudCandidate.model}`
                : t('모델 다운로드 없이 음성 전사 지원 공급자를 연결해 바로 사용하세요')}
            </div>
          </div>
          <div>
            <Btn
              size="sm"
              variant="cta"
              disabled={busy || enablingCloud}
              loading={enablingCloud}
              data-testid="calm-asr-cloud-btn"
              onClick={() => void handleEnableCloud()}
            >
              {cloudCandidate ? t('지금 사용') : t('클라우드 받아쓰기로 바꾸기')}
            </Btn>
          </div>
        </div>

        {/* Option 2: Local Whisper (Free · Offline) */}
        {hasWhisperInstall && (
          <div
            data-testid="calm-asr-option-local"
            style={{
              border: '1px solid var(--ac-line, rgba(24, 24, 27, 0.09))',
              borderRadius: 10,
              background: 'var(--ac-panel, rgba(255, 255, 255, 0.85))',
              padding: '11px 13px',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
              gap: 8,
            }}
          >
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--ac-ink, #1f1f24)' }}>
                {t('로컬 전사 (무료 · 오프라인)')}
              </div>
              <div style={{ fontSize: 12, color: 'var(--ac-muted, #6b6b76)', marginTop: 3 }}>
                {t('로컬 Whisper(base 약 145 MB) 원클릭 설치, 오디오는 업로드되지 않습니다')}
              </div>
            </div>
            <div>
              <Btn
                size="sm"
                disabled={busy || enablingCloud}
                data-testid="calm-asr-local-btn"
                onClick={onInstallLocal}
              >
                {t('지금 설치')}
              </Btn>
            </div>
          </div>
        )}
      </div>

      {/* Subtle inline footer actions: upload SRT + visual-first non-blocking escape hatch */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginTop: 10, flexWrap: 'wrap', fontSize: 12.5 }}>
        <button
          type="button"
          className="studio-link"
          data-testid="calm-asr-upload-srt-btn"
          disabled={busy || enablingCloud}
          onClick={onAttachSrt}
        >
          {t(hasSubtitle ? '자막 교체' : 'SRT 자막이 있나요? 바로 업로드')}
        </button>

        {visionAvailable && onSkipTranscription && (
          <button
            type="button"
            className="studio-link"
            style={{ color: 'var(--ac-muted, #6b6b76)', fontSize: 12 }}
            data-testid="calm-asr-skip-visual-btn"
            disabled={busy || enablingCloud}
            onClick={onSkipTranscription}
          >
            {t('음성 없음 / 게임 화면만? 전사 건너뛰기(자막 없음)')}
          </button>
        )}
      </div>
    </div>
  )
}

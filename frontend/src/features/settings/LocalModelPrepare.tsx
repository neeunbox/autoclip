import type { ReactNode } from 'react'
import { t } from '../../i18n'
import { Btn, ProgressLine, Row, StatusDot } from '../../ui'

/**
 * Shared first-enable row for local ASR (Whisper + SenseVoice):
 * prepare button, thin progress, then a ready dot. No separate wizard.
 */
export default function LocalModelPrepare({
  ready,
  preparing,
  progress,
  busy,
  hint,
  busyHint,
  error,
  onPrepare,
  onCancel,
  cancelling,
  disabled,
}: {
  ready: boolean
  preparing: boolean
  progress?: number
  busy?: boolean
  hint: ReactNode
  busyHint: string
  error?: string
  onPrepare: () => void
  onCancel?: () => void
  cancelling?: boolean
  disabled?: boolean
}) {
  return <>
    <Row label={ready ? t('모델 준비 완료') : t('로컬 모델 준비')} hint={ready ? t('설정을 저장하면 새 작업부터 이 모델을 사용합니다.') : hint}>
      {ready ? <StatusDot tone="ok" label={t('준비됨')} />
        : preparing ? <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ width: 200 }}>
            <ProgressLine percent={progress ?? 0} busy={busy} />
            <span className="ac-hint">{busyHint}</span>
          </div>
          {onCancel && <Btn size="sm" variant="text" disabled={cancelling} loading={cancelling} onClick={onCancel}>{t('취소')}</Btn>}
        </div>
        : <Btn size="sm" disabled={disabled} onClick={onPrepare}>{t('모델 준비')}</Btn>}
    </Row>
    {!!error && <p className="ac-note" role="alert">{error}</p>}
  </>
}

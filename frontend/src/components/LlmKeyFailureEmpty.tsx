import React from 'react'
import { useTranslation } from 'react-i18next'
import { t } from '../i18n'
import { Btn } from '../ui'

/** 실패 빈 상태: 원인 한 줄, 자체 키를 쓸 때의 다음 단계, 「설정 → 서비스 제공자 및 모델」을 여는 주 버튼. */
const LlmKeyFailureEmpty: React.FC<{
  errorMessage?: string
  onOpenSettings: () => void
}> = ({ errorMessage, onOpenSettings }) => {
  useTranslation()
  return (
    <div className="ac-empty" style={{ marginTop: 32 }}>
      <b>{t("사용할 수 있는 모델이 없습니다")}</b>
      <span style={{ display: 'block', maxWidth: 520, margin: '6px auto 0', lineHeight: 1.5 }}>
        {t("API 키는 직접 준비해야 합니다. 설정 → 서비스 제공자 및 모델에서 제공자, 키, 모델 이름을 입력한 뒤 연결 테스트를 실행하세요. 키는 해당 제공자 콘솔에서 발급하며 이 기기에만 저장됩니다.")}
      </span>
      {errorMessage && (
        <span className="ac-mono" style={{ display: 'block', marginTop: 10, color: 'var(--ac-muted)', wordBreak: 'break-word' }}>
          {errorMessage}
        </span>
      )}
      <div style={{ marginTop: 16 }}>
        <Btn variant="cta" size="sm" onClick={onOpenSettings}>{t("모델 설정 열기")}</Btn>
      </div>
    </div>
  )
}

export default LlmKeyFailureEmpty

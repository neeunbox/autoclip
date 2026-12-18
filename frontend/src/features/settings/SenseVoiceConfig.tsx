import { useEffect, useState } from 'react'
import { t } from '../../i18n'
import { Btn, Row } from '../../ui'
import LocalModelPrepare from './LocalModelPrepare'
import api from '../../services/api'

type SenseVoiceStatus = { status: 'not_installed' | 'installing' | 'ready' | 'error'; message: string }

/**
 * First enable reuses the Whisper prepare row (download + progress).
 */
export default function SenseVoiceConfig({ active = true }: { active?: boolean } = {}) {
  const [runtime, setRuntime] = useState<SenseVoiceStatus | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!active) return
    let alive = true
    const refresh = async () => {
      try {
        const value = await api.get<unknown, SenseVoiceStatus>('/sensevoice/status')
        if (alive) { setRuntime(value); setError('') }
      } catch { if (alive) setError(t('로컬 모델 상태를 일시적으로 읽을 수 없습니다.')) }
    }
    void refresh()
    const preparing = runtime?.status === 'installing'
    const timer = window.setInterval(() => void refresh(), preparing ? 2000 : 15000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [active, runtime?.status])
  const act = async (remove = false) => {
    setBusy(true)
    try {
      const value = remove ? await api.delete<unknown, SenseVoiceStatus>('/sensevoice')
        : await api.post<unknown, SenseVoiceStatus>('/sensevoice/prepare')
      setRuntime(value); setError('')
    } catch { setError(t('작업에 실패했습니다. 나중에 다시 시도하세요.')) }
    finally { setBusy(false) }
  }
  const preparing = runtime?.status === 'installing' || busy
  return <div className="ac-rows">
    <Row label={t('받아쓰기 모델')} hint={t('중국어, 광둥어, 영어, 일본어, 한국어를 지원하며 단어 타임스탬프로 자막을 생성합니다.')}><span>SenseVoiceSmall</span></Row>
    <LocalModelPrepare
      ready={runtime?.status === 'ready'}
      preparing={preparing && runtime?.status !== 'ready'}
      busy
      hint={runtime?.status === 'error' ? t('모델 준비에 실패했습니다. 네트워크와 디스크 공간을 확인한 후 다시 시도하세요.') : t('처음에는 인터넷으로 구성 요소와 모델을 다운로드해야 합니다. 최소 8 GB의 디스크 공간을 확보하세요. 준비 후 전사 시 오디오를 업로드하지 않습니다.')}
      busyHint={t('구성 요소와 모델 준비 중…')}
      error={error}
      disabled={!runtime || busy}
      onPrepare={() => void act()} />
    <p className="ac-note">{t('필요한 모델만 설치하며 화자 분리는 사용하지 않습니다.')} <a href="https://huggingface.co/FunAudioLLM/SenseVoiceSmall" target="_blank" rel="noreferrer">{t('모델 및 라이선스 정보')}</a></p>
    {runtime?.status === 'ready' && <details className="ac-disclosure"><summary>{t('고급')}</summary>
      <Row label={t('SenseVoice 구성 요소와 모델 삭제')} hint={t('삭제 후 사용하려면 다시 다운로드해야 합니다.')}>
        <Btn variant="danger" size="sm" disabled={busy} onClick={() => void act(true)}>{t('삭제')}</Btn>
      </Row>
    </details>}
  </div>
}

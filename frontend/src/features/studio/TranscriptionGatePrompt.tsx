import { t } from '../../i18n'
import { Btn } from '../../ui'
import { CLOUD_TRANSCRIPTION_DESTINATION, repairDestination } from './importReadiness'
import type { RecoveryState } from './transcriptionRecovery'

export interface TranscriptionGatePromptProps {
  state: RecoveryState
  busy: boolean
  /** One-click install (runtime -> model) through the shared recovery controller. */
  onInstall: () => void | Promise<void>
  /** Failed or timed out: same path as install. */
  onRetry: () => void | Promise<void>
  /** Ready: start the same import / confirmation again. */
  onContinue: () => void
  onAttach?: () => void
  navigate: (to: string) => void
}

/** The one view of the install-recovery controller (#418 rewrite), used by the import page and the confirm page.
 * Every phase has an exit: install, wait with progress, continue, or retry / transcription settings. */
export default function TranscriptionGatePrompt({ state, busy, onInstall, onRetry, onContinue, navigate, onAttach }: TranscriptionGatePromptProps) {
  const settings = () => navigate(repairDestination('settings_transcription') as string)
  // Background warmup installs stay silent even if they fail or time out; only user-triggered installs surface the prompt.
  if (state.phase === 'idle' || state.background) return null
  if (state.phase === 'install_required') return <div className="studio-readiness" role="alertdialog" aria-label={t(onAttach ? '자막 소스 선택' : '먼저 로컬 받아쓰기를 설치해야 합니다')}>
    <b>{onAttach ? t('자막 소스 선택') : t('먼저 로컬 받아쓰기를 설치해야 합니다')}</b>
    <span>{t('이 영상에는 자막이 없어 로컬 받아쓰기 구성요소(약 220 MB, 네트워크가 느리면 약 15분)가 필요하거나 클라우드 받아쓰기로 바꿀 수 있습니다.')}</span>
    <div className="studio-actions">
      {onAttach && <Btn size="sm" disabled={busy} onClick={onAttach}>{t('SRT 자막 첨부')}</Btn>}
      <Btn size="sm" disabled={busy} onClick={() => void onInstall()}>{t('지금 설치')}</Btn>
      <Btn size="sm" disabled={busy} onClick={() => navigate(CLOUD_TRANSCRIPTION_DESTINATION)}>{t('클라우드 받아쓰기로 바꾸기')}</Btn>
    </div>
  </div>
  return <div className="studio-readiness" role="alertdialog" aria-label={t('설치 완료를 기다리는 중')}>
    <b>{t('설치 완료를 기다리는 중')}</b>
    {state.phase === 'ready' ? <>
      <span>{t('로컬 전사가 준비되었습니다. 가져오기를 계속할 수 있습니다.')}</span>
      <div className="studio-actions"><Btn size="sm" disabled={busy} onClick={onContinue}>{t('가져오기 계속')}</Btn></div>
    </> : state.phase === 'failed' || state.phase === 'timeout' ? <>
      <span className="studio-error">{t(state.phase === 'timeout' ? '설치가 한동안 진행되지 않았습니다. 다시 시도하거나 전사 설정을 확인하세요.'
        : state.offline ? '지금은 로컬 백엔드에 연결할 수 없습니다. 백엔드가 복구되면 자동으로 이어서 진행하며, 다시 시도할 수도 있습니다.' : '설치 또는 모델 다운로드에 실패했습니다. 다시 시도하거나 전사 설정을 확인하세요.')}</span>
      <div className="studio-actions">
        <Btn size="sm" disabled={busy} onClick={() => void onRetry()}>{t('재시도')}</Btn>
        <Btn size="sm" disabled={busy} onClick={settings}>{t('전사 설정 열기')}</Btn>
      </div>
    </> : <>
      <span>{t(state.phase === 'downloading' ? '전사 모델을 다운로드하는 중입니다. 완료되면 계속할 수 있습니다.' : '로컬 Whisper를 설치하는 중입니다. 설치가 끝나면 시작하세요.')}</span>
      <span className="studio-muted">{t(state.phase === 'downloading'
        ? '자막이 없는 영상은 처음에 로컬 받아쓰기 구성요소를 다운로드해야 합니다(약 220 MB, 네트워크가 느리면 약 15분).'
        : '자막이 없는 영상은 처음에 로컬 받아쓰기 구성요소를 다운로드해야 합니다(약 220 MB, 네트워크가 느리면 약 15분). 기다리기 싫으면 클라우드 받아쓰기로 바꿀 수 있습니다.')}</span>
      {state.unreachable && <span className="studio-muted">{t('지금은 로컬 백엔드에 연결할 수 없어 다시 시도하는 중…')}</span>}
      {state.percent != null && <span className="studio-muted" role="progressbar" aria-valuenow={state.percent} aria-valuemin={0} aria-valuemax={100}>{t('{{percent}}% 완료', { percent: state.percent })}</span>}
      <div className="studio-actions"><Btn size="sm" onClick={settings}>{t('전사 설정 열기')}</Btn></div>
    </>}
  </div>
}

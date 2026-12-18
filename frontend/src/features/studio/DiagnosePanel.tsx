import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { t } from '../../i18n'
import { Btn, Dialog, StatusDot } from '../../ui'
import { trackDiagnoseAction, trackDiagnoseOpened } from '../../analytics/studio'
import { studioApi } from './api'
import { pageSuggestedAction, presentedFailure, type PageFailureInfo, type SuggestedAction } from './failureAction'
import { presentFailure, technicalCountText } from './failurePresentation'
import type { ImportReadiness } from './importReadiness'
import { openExample } from './openExample'

type FailureInfo = PageFailureInfo & { error?: string | null; llm_calls?: number | null }

const CHECKS = [
  ['analysis', '분석 모델'],
  ['transcription', '음성 전사'],
  ['visual', '화면 이해'],
  ['ffmpeg', '영상 처리'],
] as const

export type ReadinessRow = { key: string; tone: 'ok' | 'error' | 'muted'; name: string; status: string }

/** Raw vendor or stack text for the detail panel. The card already shows a short sentence. */
export function detailBeyond(shown: string | null | undefined, raw: string | null | undefined): string {
  const full = (raw || '').trim()
  const brief = (shown || '').trim()
  if (!full || full === brief || brief.includes(full)) return ''
  return full
}

/** Four readiness rows CreativeImport already probes: analysis, transcription, visual, ffmpeg. */
export function readinessRows(report?: ImportReadiness | null): ReadinessRow[] {
  return CHECKS.map(([key, name]) => {
    const check = report?.checks?.[key]
    if (!check || typeof check.ok !== 'boolean') return { key, tone: 'muted', name, status: '확인 중' }
    if (check.ok) return { key, tone: 'ok', name, status: '준비됨' }
    return { key, tone: 'error', name, status: '아직 준비되지 않음' }
  })
}

export default function DiagnosePanel({ open, onClose, info, reason, onSettings, readiness }: {
  open: boolean
  onClose: () => void
  info: FailureInfo
  reason?: string | null
  onSettings: (destination: string) => void
  /** Tests pass a report. Omitted: the panel loads the same /studio/readiness probe as import. */
  readiness?: ImportReadiness | null
}) {
  const navigate = useNavigate()
  const [fetched, setFetched] = useState<ImportReadiness | null | undefined>(undefined)
  const [exampleBusy, setExampleBusy] = useState(false)
  const [exampleError, setExampleError] = useState('')
  const diagnosis = pageSuggestedAction(info)
  const suggestion = diagnosis.action
  const card = presentedFailure(info, reason)
  const rawDetail = detailBeyond(card.reason, info.error)
  const report = readiness !== undefined ? readiness : fetched

  useEffect(() => {
    if (!open) return
    trackDiagnoseOpened(diagnosis.errorCode, suggestion?.id)
  }, [open, diagnosis.errorCode, suggestion?.id])

  useEffect(() => {
    if (!open || readiness !== undefined) return
    let cancel = false
    setFetched(undefined)
    void studioApi.readiness()
      .then(value => { if (!cancel) setFetched(value) })
      .catch(() => { if (!cancel) setFetched(null) })
    return () => { cancel = true }
  }, [open, readiness])

  const runSuggestion = (next: SuggestedAction) => {
    if (next.kind === 'note' || next.id === 'keep_window') return
    trackDiagnoseAction(next.id)
    onClose()
    if (next.kind === 'settings' && next.destination) onSettings(next.destination)
    else if (next.kind === 'home') navigate(next.destination || '/')
  }

  const tryExample = async () => {
    trackDiagnoseAction('example')
    setExampleBusy(true)
    setExampleError('')
    try {
      await openExample(navigate)
    } catch {
      setExampleError(t('예시 프로젝트를 지금은 사용할 수 없습니다'))
    } finally {
      setExampleBusy(false)
    }
  }

  return <Dialog open={open} onClose={onClose} title={t('어디가 잘못됐는지 보기')}
    description={t('같은 오류가 연속으로 났습니다. 다시 시도하기 전에 준비 상태를 확인하세요.')}
    footer={<div className="studio-actions">
      <Btn disabled={exampleBusy} onClick={onClose}>{t('닫기')}</Btn>
      <Btn loading={exampleBusy} onClick={() => void tryExample()}>{t('예시 영상으로 한 번 해 보기')}</Btn>
    </div>}>
    <div className="studio-diagnose">
      <p className="studio-muted">{t('준비 상태')}</p>
      <div className="studio-readiness" role="status" aria-label={t('준비 상태')}>
        {readinessRows(report).map(row => <div className="studio-readiness-row" key={row.key}>
          <StatusDot tone={row.tone} label={`${t(row.name)} · ${t(row.status)}`} />
        </div>)}
      </div>
      <p className="studio-muted">{t('지난 실패')}</p>
      <p className="studio-error">{card.step ? <>{t(card.step)}：{t(card.reason)}</> : t(card.reason)}</p>
      {rawDetail && <pre className="studio-error-raw">{rawDetail}</pre>}
      {(() => {
        const technical = technicalCountText(presentFailure({ llm_calls: info.llm_calls, billable_calls_before_failure: info.billable_calls_before_failure }))
        return technical ? <p className="studio-muted">{t(technical, { requests: info.llm_calls, successes: info.billable_calls_before_failure })}</p> : null
      })()}
      {suggestion && <>
        <p className="studio-muted">{t('먼저 이것을 해 보세요')}</p>
        {suggestion.kind === 'note'
          ? <p>{t(suggestion.label)}</p>
          : <Btn variant="cta" onClick={() => runSuggestion(suggestion)}>{t(suggestion.label)}</Btn>}
      </>}
      {exampleError && <p className="studio-error" role="alert">{exampleError}</p>}
    </div>
  </Dialog>
}

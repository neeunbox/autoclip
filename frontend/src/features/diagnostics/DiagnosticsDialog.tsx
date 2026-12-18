import { useEffect, useRef, useState } from 'react'
import { acToast } from '../../ui/toast'
import { t } from '../../i18n'
import { useTranslation } from 'react-i18next'
import { Btn, Dialog } from '../../ui'
import { diagnosticsApi, type DiagnosticsCase, type DiagnosticsPreview } from '../../services/api'

/** One explicit submission. Media stays unchecked until the user selects it. */
export default function DiagnosticsDialog({ open, onClose, projectId, attemptId }: {
  open: boolean
  onClose: () => void
  projectId?: string
  attemptId?: string
}) {
  useTranslation()
  const [preview, setPreview] = useState<DiagnosticsPreview | null>(null)
  const [roles, setRoles] = useState<string[]>([])
  const [background, setBackground] = useState(false)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<DiagnosticsCase | null>(null)
  const [localSaveId, setLocalSaveId] = useState('')
  const session = useRef(0)

  useEffect(() => {
    if (!open || !projectId) return
    setRoles([])
    setBackground(false)
    setResult(null)
    setPreview(null)
    setLocalSaveId('')
    setBusy(false)
    let cancel = false
    diagnosticsApi.preview(projectId, attemptId || '')
      .then((value) => { if (!cancel) setPreview(value) })
      .catch(() => { if (!cancel) setPreview(null) })
    return () => { cancel = true; session.current++ }
  }, [open, projectId, attemptId])

  useEffect(() => {
    if (!open || !localSaveId) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    const check = async () => {
      try {
        const item = await diagnosticsApi.getCase(localSaveId)
        if (!active) return
        if (item.status === 'saved_local') {
          setResult(item)
          setLocalSaveId('')
          acToast.success(t('이 컴퓨터에 저장했습니다.'))
          return
        }
        if (!['queued', 'uploading', 'needs_endpoint', 'offline'].includes(item.status)) {
          setLocalSaveId('')
          setResult(null)
          acToast.error(t('저장하지 못했습니다. 다시 시도하세요.'))
          return
        }
      } catch (error) {
        if (!active) return
        if ((error as { response?: { status?: number } }).response?.status === 404) {
          setResult(null)
          setLocalSaveId('')
          acToast.error(t('저장하지 못했습니다. 다시 시도하세요.'))
          return
        }
      }
      timer = setTimeout(check, 1000)
    }
    void check()
    return () => { active = false; clearTimeout(timer) }
  }, [open, localSaveId])

  const toggle = (role: string) => {
    setRoles((current) => current.includes(role) ? current.filter((item) => item !== role) : [...current, role])
  }

  const resolvedAttemptId = attemptId || preview?.manifest.attempt?.attempt_id || ''

  const send = async (saveLocal: boolean) => {
    if (!projectId || !resolvedAttemptId) return
    const currentSession = session.current
    setBusy(true)
    try {
      const value = await diagnosticsApi.submit({
        project_id: projectId,
        attempt_id: resolvedAttemptId,
        roles,
        informed: true,
        full_original_ack: roles.includes('original'),
        subtitle_ack: roles.includes('subtitle'),
        also_enable_background: background,
        save_local: saveLocal,
      })
      if (session.current !== currentSession) return
      setResult(value)
      if (value.status === 'saved_local') acToast.success(t('이 컴퓨터에 저장했습니다.'))
      else if (saveLocal) setLocalSaveId(value.id)
      else acToast.success(t('진단을 대기열에 넣었습니다'))
    } catch (error) {
      if (session.current !== currentSession) return
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      acToast.error(detail === 'notice_required' ? t('먼저 시작 안내에서 자동 전송 여부를 확인해 주세요.') : t('진단을 보내지 못했습니다'))
    } finally {
      if (session.current === currentSession) setBusy(false)
    }
  }

  const attempt = preview?.manifest.attempt
  const available = new Set((preview?.files || []).filter((file) => !file.rejected).map((file) => file.role))

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t('진단 보내기')}
      description={t('보낼 내용을 확인하세요. 이번 한 번의 소재는 직접 선택하기 전에는 포함되지 않습니다. 안내를 확인한 뒤의 자동 전송에서 로컬 영상은 압축한 짧은 조각을 보냅니다. 원본 전체는 기본으로 꺼져 있습니다. 영상 링크는 정리한 링크만 보내고, 받아 둔 영상은 보내지 않습니다. 업로드된 진단은 14일 후 자동으로 삭제됩니다. 문제를 조사하고 제품을 개선하기 위한 것이며 모델 학습에는 쓰지 않습니다.')}
      footer={
        <div className="right">
          <Btn size="sm" onClick={onClose}>{t('닫기')}</Btn>
          {!result && <Btn size="sm" disabled={busy || !resolvedAttemptId} onClick={() => void send(true)}>{t('이 컴퓨터에 저장')}</Btn>}
          {!result && <Btn size="sm" variant="cta" loading={busy} disabled={!resolvedAttemptId} onClick={() => void send(false)}>{t('내용을 확인하고 보내기')}</Btn>}
          {result?.id && <Btn size="sm" onClick={() => void diagnosticsApi.remove(result.id).then(onClose).catch(() => acToast.error(t('삭제 실패')))}>{localSaveId || result.status === 'saved_local' ? t('삭제') : t('올린 진단 삭제')}</Btn>}
        </div>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {!resolvedAttemptId && <p className="ac-note">{t('이 실패에는 연결할 시도 번호가 없습니다. 피드백은 여전히 보낼 수 있습니다.')}</p>}
        {attempt && (
          <div className="ac-context" title={t('진단과 함께 보낼 항목')}>
            {attempt.error_code && <span>{attempt.error_code}</span>}
            {attempt.failure_stage && <span>{attempt.failure_stage}</span>}
            {typeof attempt.sequence === 'number' && <span>{`#${attempt.sequence}`}</span>}
            {preview?.manifest.source_link && <span>{preview.manifest.source_link}</span>}
          </div>
        )}
        <p className="ac-note">{t('API 키, 자막 본문, 프로젝트 이름, 개인 경로는 포함하지 않습니다. 자동으로 보내는 것은 민감 정보를 뺀 진단입니다. 원본 전체와 짧은 조각은 따로 끌 수 있습니다.')}</p>
        <label className="ac-note"><input type="checkbox" checked={roles.includes('excerpt')} disabled={!available.has('excerpt')} onChange={() => toggle('excerpt')} /> {t('압축한 약 60초 (실패 시각이 있으면 그 주변)')}</label>
        <label className="ac-note"><input type="checkbox" checked={roles.includes('original')} disabled={!available.has('original')} onChange={() => toggle('original')} /> {t('원본 전체 (이번에는 체크 필요)')}</label>
        <label className="ac-note"><input type="checkbox" checked={roles.includes('subtitle')} disabled={!available.has('subtitle')} onChange={() => toggle('subtitle')} /> {t('자막 텍스트 (선택하기 전에는 보내지 않음)')}</label>
        <label className="ac-note"><input type="checkbox" checked={background} onChange={(event) => setBackground(event.target.checked)} /> {t('이후 실패에도 민감 정보를 뺀 진단을 자동으로 보내기')}</label>
        <p className="ac-note">{t('이 옵션을 켠 뒤의 새 실패에만 적용됩니다. 이전 실패는 보내지 않습니다.')}</p>
        {localSaveId && <p className="ac-note" role="status">{t('처리 중. 잠시 기다려 주세요…')}</p>}
        {result?.export_path && <p className="ac-note" role="status">{result.export_path}</p>}
      </div>
    </Dialog>
  )
}

import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { t } from '../../../i18n'
import { Btn } from '../../../ui'
import { useWorkspace } from '../useWorkspace'

/** Supports `/project/:id/studio` direct entry by opening the first ready or newest draft. */
export default function StudioDraftRedirect({ projectId }: { projectId: string }) {
  useTranslation()
  const navigate = useNavigate()
  const { workspace, loading, loaded, error, refresh } = useWorkspace(projectId)

  useEffect(() => {
    if (!loaded || !workspace.drafts.length) return
    const firstCompletedVariant = workspace.output_variants?.find(v => v.status === 'completed' && v.draft_id)
    const targetDraft =
      (firstCompletedVariant && workspace.drafts.find(d => d.id === firstCompletedVariant.draft_id)) ||
      workspace.drafts[0]
    if (!targetDraft) return
    const variant = workspace.output_variants?.find(v => v.draft_id === targetDraft.id)
    const params = new URLSearchParams()
    if (variant) params.set('variant', variant.id)
    if (variant?.render_job_id) params.set('export', variant.render_job_id)
    const qs = params.toString()
    navigate(`/project/${projectId}/studio/${targetDraft.id}${qs ? `?${qs}` : ''}`, { replace: true })
  }, [loaded, workspace, projectId, navigate])

  if (loaded && !workspace.drafts.length) {
    return (
      <div className="ac-page">
        <button className="ac-back" onClick={() => navigate(`/project/${projectId}`)}>{t('‹ 프로젝트로 돌아가기')}</button>
        <div className="ac-empty">
          <b>{t('studio.workbench.no_drafts')}</b>
          {t('studio.workbench.no_drafts_hint')}
          <div style={{ marginTop: 14 }}>
            <Btn size="sm" onClick={() => navigate(`/project/${projectId}`)}>{t('‹ 프로젝트로 돌아가기')}</Btn>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="ac-page">
      <button className="ac-back" onClick={() => navigate(`/project/${projectId}`)}>{t('‹ 프로젝트로 돌아가기')}</button>
      <div className="ac-empty">
        <b>{loading ? t('초안 불러오는 중…') : t('초안을 열 수 없습니다')}</b>
        {error ? t(error) : ''}
        {error && <Btn onClick={refresh}>{t('재시도')}</Btn>}
      </div>
    </div>
  )
}

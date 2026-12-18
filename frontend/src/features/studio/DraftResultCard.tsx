import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Btn, Icon, fmtDuration } from '../../ui'
import { exportPoster, studioApi } from './api'
import { trackOutputPlayed } from '../../analytics/studio'
import { draftExportState, type ExportStatus } from './draftExportState'
import StudioDownloadLink from './StudioDownloadLink'
import OutputFeedback from './OutputFeedback'
import { studioPublishPreviewPath } from './outputVariantPublish'
import { Draft, RenderJob, draftDuration, languages } from './types'

const statusLabels: Record<ExportStatus, string> = {
  draft: '내보내기 전', queued: '排队中', rendering: '내보내는 중',
  ready: '내보내기 완료', failed: '내보내기 실패', updated: '수정됨 · 다시 내보내기 필요',
}

export default function DraftResultCard({ projectId, draft, jobs, onEdit, onExport, onHistory, allowExport = true }: {
  projectId: string; draft: Draft; jobs: RenderJob[]
  onEdit: () => void; onExport: () => void; onHistory: () => void; allowExport?: boolean
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { status, completed, active, failure, previous } = draftExportState(draft, jobs)
  const thumbnail = studioApi.thumbnail(projectId, draft.id, draft.revision, completed?.job_id)
  const [failedThumbnail, setFailedThumbnail] = useState('')
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [feedbackSent, setFeedbackSent] = useState(false)
  const playedRef = useRef(false)
  const poster = completed && exportPoster(projectId, completed)
  const thumbnailLabel = completed ? t('내보낸 영상 V{{revision}}', { revision: draft.revision }) : t('원본 미리보기 · 스타일은 내보낸 영상에 적용')
  const language = draft.language === 'source' ? t('원래 언어') : languages.find(l => l.value === draft.language)?.label ?? draft.language
  const aspect = t(draft.aspect === 'portrait' ? '9:16 세로' : draft.aspect === 'landscape' ? '16:9 가로' : '원본 화면 비율')
  const metaLine = [aspect, language].filter(Boolean).join(' · ')
  const statusTag = status !== 'ready' ? `${t(statusLabels[status])}${active ? ` · ${active.percent ?? 0}%` : ''}` : ''

  return <article className="ac-card studio-output-card" aria-label={`${draft.title} · ${t(statusLabels[status])}`} data-draft-id={draft.id} data-draft-status={status}>
    {completed ? <div className="studio-variant-thumb" title={poster ? t('커버') : thumbnailLabel}>
      <video className="studio-variant-video" aria-label={t('완성 영상 재생')} controls preload="metadata"
        onPlay={() => { if (!playedRef.current) { playedRef.current = true; trackOutputPlayed(projectId) } }}
        poster={poster || thumbnail} src={studioApi.video(projectId, completed.job_id)} />
      <span className="ac-tag ac-tag--tl">{t('사용자 지정')}</span>
      <span className="ac-tag ac-tag--br">{fmtDuration(completed.result?.duration ?? draftDuration(draft))}</span>
      {statusTag && <span className="ac-tag studio-output-progress" role="status">{statusTag}</span>}
    </div> :
      <button type="button" className="ac-card-thumb studio-thumb studio-variant-thumb" onClick={onEdit}
        aria-label={t('{{title}} 미리보기', { title: draft.title })} title={thumbnailLabel}>
        {failedThumbnail === thumbnail
          ? <span className="studio-thumbnail-fallback">{t('미리보기 불가 · 클릭하여 보기')}</span>
          : <img key={thumbnail} src={thumbnail} alt={thumbnailLabel} loading="lazy" onError={() => setFailedThumbnail(thumbnail)} />}
        <span className="play" aria-hidden="true"><span><Icon.Play size={18} /></span></span>
        <span className="ac-tag ac-tag--tl">{t('사용자 지정')}</span>
        <span className="ac-tag ac-tag--br">{fmtDuration(draftDuration(draft))}</span>
        {statusTag && <span className="ac-tag studio-output-progress" role="status">{statusTag}</span>}
      </button>}
    <div className="ac-card-body studio-draft-content">
      <h2 className="ac-card-title">{draft.title}</h2>
      {metaLine && <p className="studio-result-meta">{metaLine}</p>}
      {draft.fallback_origin === 'local_quick_cut' && <p className="studio-output-hint">{t('빠른 대체 컷 · 편집 및 내보내기 가능')}</p>}
      {status === 'failed' && <p className="studio-error">{failure?.error || t('다시 내보내세요. 초안은 저장되어 있습니다.')}</p>}
      {status === 'ready' && failure && <p className="studio-output-hint">{t('이 버전의 내보내기가 실패한 적이 있습니다. 완료된 파일은 다운로드할 수 있습니다.')}</p>}
      {previous && !completed && <button className="studio-link" onClick={onHistory}>{t('내보낸 이전 버전 V{{revision}} 보기', { revision: previous.revision })}</button>}
      <div className="ac-card-foot"><div className={`ac-card-actions${completed ? ' ac-card-actions--with-edit' : ''}`}>
        {completed && <StudioDownloadLink className="studio-output-download" projectId={projectId} jobId={completed.job_id} draftId={draft.id} />}
        {active ? <Btn size="sm" onClick={onHistory}>{t('진행 상황 보기')}</Btn>
          : !completed && allowExport && <Btn size="sm" variant="cta" data-testid="draft-export-btn" data-draft-id={draft.id} aria-label={`${t(status === 'failed' ? '내보내기 재시도' : '영상 내보내기')} · ${draft.title}`} onClick={onExport}>{t(status === 'failed' ? '내보내기 재시도' : '영상 내보내기')}</Btn>}
        {completed
          ? <>
              <Btn size="sm" aria-label={`${t('发布')} · ${draft.title}`} onClick={() => navigate(studioPublishPreviewPath(projectId, draft.id, completed.job_id))}>{t('发布')}</Btn>
              <Btn size="sm" className="studio-card-edit-btn" data-testid="draft-edit-btn" data-draft-id={draft.id} title={t('편집')} aria-label={`${t('미리보기 및 수정')} · ${draft.title}`} onClick={onEdit}><Icon.Edit size={14} /><span>{t('편집')}</span></Btn>
              <Btn size="sm" variant="text" className={`studio-card-dislike-btn${feedbackOpen ? ' is-active' : ''}${feedbackSent ? ' is-sent' : ''}`} title={t('결과가 아쉬운가요? 피드백 보내기')} aria-label={`${t('결과가 아쉬운가요? 피드백 보내기')} · ${draft.title}`} aria-pressed={feedbackOpen} onClick={() => setFeedbackOpen(v => !v)}><Icon.ThumbsDown size={15} /></Btn>
            </>
          : <Btn size="sm" className="studio-card-edit-btn" data-testid="draft-edit-btn" data-draft-id={draft.id} title={t('편집')} aria-label={`${t('미리보기 및 수정')} · ${draft.title}`} onClick={onEdit}><Icon.Edit size={14} /><span>{t('편집')}</span></Btn>}
      </div></div>
      {feedbackOpen && (
        <OutputFeedback
          projectId={projectId}
          variant={{}}
          trigger="card_dislike"
          onSubmitted={() => setFeedbackSent(true)}
          onDone={() => setFeedbackOpen(false)}
        />
      )}
    </div>
  </article>
}

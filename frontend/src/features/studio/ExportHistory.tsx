import { useTranslation } from 'react-i18next'
import { getLocale } from '../../i18n'
import StudioDownloadLink from './StudioDownloadLink'
import { Link } from 'react-router-dom'
import { studioPublishPreviewPath } from './outputVariantPublish'
import type { OutputVariant, RenderJob } from './types'
import { Dialog, ProgressLine } from '../../ui'
export default function ExportHistory({ projectId, jobs, variants, open, onClose }: { projectId: string; jobs: RenderJob[]; variants?: OutputVariant[]; open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  return <Dialog open={open} onClose={onClose} title={t('내보내기 기록')} description={t('각 내보내기의 영상과 초안 버전을 보관합니다.')}>
    {!jobs.length && <p className="studio-muted">{t('아직 내보내기 기록이 없습니다. 초안을 선택해 내보내세요.')}</p>}
    {jobs.map(job => {
      const matched = variants?.find(v => v.render_job_id === job.job_id)
      const displayTitle = matched?.post?.title || job.title
      return <div key={job.job_id} className="studio-history-row"><b>{displayTitle}</b><span className="studio-muted">V{job.revision} · {new Date(job.created_at).toLocaleString(getLocale())}</span>
        {job.status === 'completed' ? <><StudioDownloadLink className="ac-btn" projectId={projectId} jobId={job.job_id}/><Link className="studio-link" to={studioPublishPreviewPath(projectId, job.draft_id, job.job_id, matched?.id)}>{t('이 버전 게시')}</Link>{job.result?.warnings?.map(w => <p className="studio-muted" key={w}>{t(w)}</p>)}</> : job.status === 'failed' ? <p className="studio-error">{t(job.error || '')}</p> : <><ProgressLine percent={job.percent} /><span className="studio-muted">{t(job.status === 'queued' ? '排队中' : '렌더링 중')} · {job.percent}%</span></>}
      </div>
    })}
  </Dialog>
}

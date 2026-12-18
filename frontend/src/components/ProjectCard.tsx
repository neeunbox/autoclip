import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import React, { useState, useEffect, useRef } from 'react'
import { Dropdown } from 'antd'
import { useNavigate } from 'react-router-dom'
import { Project } from '../store/useProjectStore'
import { projectApi } from '../services/api'
import { studioApi } from '../features/studio/api'
import { errorText } from '../features/studio/errorText'
import { UnifiedStatusBar } from './UnifiedStatusBar'
import ProjectCardProgress from './ProjectCardProgress'
import type { StudioProgressView } from '../features/studio/studioProgress'
import FeedbackDialog from './FeedbackDialog'
import DiagnosticsDialog from '../features/diagnostics/DiagnosticsDialog'
import { useSimpleProgressStore } from '../stores/useSimpleProgressStore'
import { Btn, Dialog, Icon, StatusDot, acToast } from '../ui'
import { llmFailureText } from '../utils/llmFailure'
import { countPreservedResults, presentFailure, type PrimaryAction } from '../features/studio/failurePresentation'
import DiagnosePanel from '../features/studio/DiagnosePanel'
import { stageBrowserCookieRecovery } from '../features/studio/browserCookieRecovery'
import SwitchModelDialog from '../features/studio/SwitchModelDialog'
import type { SwitchModelOption } from '../features/studio/switchModelOptions'
import { weakLocalTimelineFailure } from '../utils/timelineFailure'
import { isSourceDownloading, readDownloadProgress } from '../utils/downloadProgress'
import { useFlag } from '../analytics/flags'
// import { 
//   getProjectStatusConfig, 
//   calculateProjectProgress, 
//   normalizeProjectStatus,
//   getProgressStatus 
// } from '../utils/statusUtils'
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import timezone from 'dayjs/plugin/timezone'
import utc from 'dayjs/plugin/utc'
import 'dayjs/locale/zh-cn'

dayjs.extend(relativeTime)
dayjs.extend(timezone)
dayjs.extend(utc)
dayjs.locale('zh-cn')

// Tracks which project ids have already had a best-effort auto-start, surviving
// component remounts (the list briefly unmounts while HomePage shows its
// loading spinner). A useRef would reset on every remount and let auto-start
// fire again, which created an infinite onRetry→loadProjects→remount loop.
// Project ids are unique per import, so once-per-session is exactly right.
const autoStartedProjectIds = new Set<string>()

interface ProjectCardProps {
  project: Project
  onDelete: (id: string) => void
  onRetry?: (id: string) => void | Promise<void>
  onChangeVideo?: () => void
  onClick?: () => void
  /** One already-connected replacement. Absent means the card offers model settings. */
  replacement?: { displayName: string } | null
  /** X2: usable connections for SwitchModelDialog (F2 try-run ok). */
  switchOptions?: SwitchModelOption[]
  /** Usable analysis connection count (includes current; drives switch_model vs settings). */
  connectionCount?: number
  /** Catalog provider of the failed analysis binding (sponsor → recharge). */
  analysisProvider?: string | null
  onSwitchAndRetry?: (id: string, choice?: { connectionId: string; model: string }) => void | Promise<void>
}

function suggestLine(name: string) {
  const text = t('{{model}}(으)로 바꿔 다시 시도', { model: name })
  const at = text.indexOf(name)
  if (at < 0) return text
  return <>{text.slice(0, at)}<strong>{name}</strong>{text.slice(at + name.length)}</>
}

const ProjectCard: React.FC<ProjectCardProps> = ({ project, onDelete, onRetry, onChangeVideo, onClick, replacement, switchOptions, connectionCount, onSwitchAndRetry }) => {
  useTranslation()
  const navigate = useNavigate()
  const workbenchOn = useFlag('studio_workbench_v2') === true
  const creative = project.settings?.creative || project.processing_config?.creative
  const isVisual = ['highlight', 'promo'].includes(creative?.goal)
  const isManaged = isVisual || !!project.settings?.smart_import || !!project.processing_config?.smart_import
  const [videoThumbnail, setVideoThumbnail] = useState<string | null>(null)
  const [thumbnailLoading, setThumbnailLoading] = useState(false)
  const [isRetrying, setIsRetrying] = useState(false)
  const retryLock = useRef(false)
  const [retryError, setRetryError] = useState('')
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [switchOpen, setSwitchOpen] = useState(false)
  const [liveProgress, setLiveProgress] = useState<StudioProgressView | null>(null)

  // 분류 정보 가져오기
  const isExample = !!(project.settings?.example || project.processing_config?.example)
  const getCategoryInfo = (category?: string) => {
    const categoryMap: Record<string, string> = {
      default: t("기본값"), knowledge: t("교육·과학"), business: t("경제·금융"),
      opinion: t("의견·논평"), experience: t("경험 공유"), speech: t("강연·토크쇼"),
      content_review: t("해설"), entertainment: t("娱乐内容"),
    }
    return categoryMap[category || 'default'] || categoryMap.default
  }

  // 썸네일 캐시 관리
  const thumbnailCacheKey = `thumbnail_${project.id}`
  
  // 프로젝트 영상 썸네일 생성(캐시 포함)
  useEffect(() => {
    const generateThumbnail = async () => {
      // 백엔드가 제공하는 썸네일을 우선 사용
      if (project.thumbnail) {
        setVideoThumbnail(project.thumbnail)
        console.log(`백엔드가 준 썸네일 사용: ${project.id}`)
        return
      }
      
      if (!project.video_path) {
        console.log('프로젝트에 영상 경로가 없음:', project.id)
        return
      }
      
      // 캐시 확인
      const cachedThumbnail = localStorage.getItem(thumbnailCacheKey)
      if (cachedThumbnail) {
        setVideoThumbnail(cachedThumbnail)
        return
      }
      
      setThumbnailLoading(true)
      
      try {
        const video = document.createElement('video')
        video.crossOrigin = 'anonymous'
        video.muted = true
        video.preload = 'metadata'
        
        // 가능한 여러 영상 파일 경로를 시도
        const possiblePaths = [studioApi.source(project.id)]
        
        let videoLoaded = false
        
        for (const path of possiblePaths) {
          if (videoLoaded) break
          
          try {
            const videoUrl = path
            console.log('영상 불러오기 시도:', videoUrl)
            
            await new Promise((resolve, reject) => {
              const timeoutId = setTimeout(() => {
                reject(new Error(t("동영상 로딩 시간 초과")))
              }, 10000) // 10초 타임아웃
              
              video.onloadedmetadata = () => {
                clearTimeout(timeoutId)
                console.log('영상 메타데이터 불러오기 성공:', videoUrl)
                video.currentTime = Math.min(5, video.duration / 4) // 영상 1/4 지점 또는 5초 지점의 프레임을 가져옴
              }
              
              video.onseeked = () => {
                clearTimeout(timeoutId)
                try {
                  const canvas = document.createElement('canvas')
                  const ctx = canvas.getContext('2d')
                  if (!ctx) {
                    reject(new Error(t("Canvas 컨텍스트를 가져올 수 없습니다")))
                    return
                  }
                  
                  // 적절한 썸네일 크기 설정
                  const maxWidth = 320
                  const maxHeight = 180
                  const aspectRatio = video.videoWidth / video.videoHeight
                  
                  let width = maxWidth
                  let height = maxHeight
                  
                  if (aspectRatio > maxWidth / maxHeight) {
                    height = maxWidth / aspectRatio
                  } else {
                    width = maxHeight * aspectRatio
                  }
                  
                  canvas.width = width
                  canvas.height = height
                  ctx.drawImage(video, 0, 0, width, height)
                  
                  const thumbnail = canvas.toDataURL('image/jpeg', 0.7)
                  setVideoThumbnail(thumbnail)
                  
                  // 썸네일 캐시
                  try {
                    localStorage.setItem(thumbnailCacheKey, thumbnail)
                  } catch (e) {
                    // localStorage 공간이 부족하면 오래된 캐시를 정리
                    const keys = Object.keys(localStorage).filter(key => key.startsWith('thumbnail_'))
                    if (keys.length > 50) { // 썸네일 캐시를 최대 50개까지 유지
                      keys.slice(0, 10).forEach(key => localStorage.removeItem(key))
                      localStorage.setItem(thumbnailCacheKey, thumbnail)
                    }
                  }
                  
                  videoLoaded = true
                  resolve(thumbnail)
                } catch (error) {
                  reject(error)
                }
              }
              
              video.onerror = (error) => {
                clearTimeout(timeoutId)
                console.error('영상 불러오기 실패:', videoUrl, error)
                reject(error)
              }
              
              video.src = videoUrl
            })
            
            break // 성공적으로 로드되면 반복문을 빠져나감
          } catch (error) {
            console.warn(`경로 ${path} 불러오기 실패:`, error)
            continue // 다음 경로를 시도
          }
        }
        
        if (!videoLoaded) {
          console.error('모든 영상 경로 불러오기 실패')
        }
      } catch (error) {
        console.error('썸네일 생성 중 오류:', error)
      } finally {
        setThumbnailLoading(false)
      }
    }
    
    generateThumbnail()
  }, [project.id, project.video_path, project.thumbnail, thumbnailCacheKey])

  // 소스 진행률은 API의 settings에 있다(백엔드 필드 이름은 processing_config).
  // 필드를 잘못 읽으면 진행률이 항상 0이 되어, 아래에서 모든 pending을 5%로 그리게 된다.
  const downloadProgress = readDownloadProgress(project)
  const isDownloading = isSourceDownloading(project)
  const awaitingConfirmation = project.status === 'pending' && !!(project.settings?.awaiting_confirmation || project.processing_config?.awaiting_confirmation)
  const isImporting = project.status === 'pending' && !isDownloading && !awaitingConfirmation
  // An automatic Studio run that ended failed/partial (including one interrupted by a restart,
  // RC156 #13) is regenerated from the project page (Studio retry → /studio/{id}/analyze, or
  // per-version retry), not by re-running the import screening.
  
  // 상태 정규화 처리
  const normalizedStatus = project.status === 'error' ? 'failed' : 
                          isDownloading ? 'downloading' :
                          isImporting ? 'importing' : project.status
  
  // 디버그 정보
  console.log('ProjectCard Debug:', {
    projectId: project.id,
    projectStatus: project.status,
    downloadProgress,
    isDownloading,
    isImporting,
    normalizedStatus,
    processingConfig: project.processing_config
  })

  // pending 상태의 프로젝트를 자동으로 시작한다(다운로드 중인 프로젝트는 제외).
  // 핵심: 프로젝트마다 자동 시도는 최대 한 번이며, 실패해도 toast를 띄우지 않는다.
  // 예전에는 여기서 isRetrying을 의존성에 넣고 handleRetry 안에서 isRetrying을 뒤집어서,
  // effect가 반복 실행되었고 → 아직 다운로드가 끝나지 않은 Bilibili 프로젝트에 POST /process 를 마구 보내(반환:
  // 400 "Video file not found") → 화면 가득 「다시 시도하지 못했습니다」가 떴다. 다운로드가 끝나면 백엔드가 자동으로
  // 파이프라인을 시작하므로, 여기서는 한 번 「최선을 다하는」 시작만 하면 된다.
  useEffect(() => {
    if (
      !isManaged && project.status === 'pending' &&
      !isDownloading &&
      !autoStartedProjectIds.has(project.id)
    ) {
      autoStartedProjectIds.add(project.id)
      // Best-effort, one-shot per project. Uploads (file already present) start
      // processing; Bilibili imports whose download isn't done yet return 400 here —
      // that's fine, the backend auto-starts the pipeline when the download
      // completes. Silent + no onRetry so this never drives the parent's
      // toast/reload path.
      handleRetry({ silent: true })
    }
  }, [project.status, project.id, isDownloading, isManaged])
  
  // 진행률 퍼센트 계산
  const progressPercent = project.status === 'completed' ? 100 : 
                         project.status === 'failed' ? 0 :
                         isDownloading ? downloadProgress : // 다운로드 중에는 실제 다운로드 진행률을 표시
                         isImporting ? 5 : // pending 상태는 5% 진행률로 표시해 처리 대기 중임을 나타냄
                         project.current_step && project.total_steps ? 
                         Math.round((project.current_step / project.total_steps) * 100) : 
                         project.status === 'processing' ? 10 : 0

  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false)
  const [diagnoseOpen, setDiagnoseOpen] = useState(false)
  const failedProgress = useSimpleProgressStore((st) => st.getProgress(project.id))
  const failureContext = {
    source: 'failure' as const,
    project_id: project.id,
    stage: failedProgress?.stage,
    error_message: project.error_message || failedProgress?.message || undefined,
    error_code: project.error_code || undefined,
    unexpected_type: (typeof project.unexpected_type === 'string' ? project.unexpected_type
      : typeof project.processing_config?.unexpected_type === 'string' ? project.processing_config.unexpected_type
      : typeof project.settings?.unexpected_type === 'string' ? project.settings.unexpected_type
      : undefined) || undefined,
  }
  const upstream = project.upstream_error_type || project.processing_config?.upstream_error_type || project.settings?.upstream_error_type
  const upstreamType = typeof upstream === 'string' ? upstream : null
  const rawFailure = project.error_message || failedProgress?.message
  const failureText = llmFailureText(rawFailure, project.error_code, upstreamType)
  // Home card must never show only 「처리 실패」/bare 「오류」: promote empty/bare copy via
  // the same step+reason helper the studio FailureActions use (#491/#500 tip soft).
  const billableRaw = project.processing_config?.billable_calls_before_failure
    ?? project.settings?.billable_calls_before_failure
  const billableCount = Number(billableRaw)
  const indexed = project.processing_config || {}
  const mirrored = project.settings || {}
  const projectedPreserved = indexed.preserved_result_count ?? mirrored.preserved_result_count
  // Old rows have no preserved_result_count. Use only the counts already on the
  // project; do not invent collections or export jobs the index never stored.
  const preservedCount = typeof projectedPreserved === 'number'
    ? Math.max(0, projectedPreserved)
    : countPreservedResults({
      drafts: Number(indexed.studio_draft_count ?? mirrored.studio_draft_count ?? 0) || 0,
      completedVariants: Number(indexed.studio_completed_variant_count ?? mirrored.studio_completed_variant_count ?? 0) || 0,
      clips: Number(project.total_clips || 0) || 0,
    })
  const requestCount = Number(indexed.llm_calls ?? mirrored.llm_calls)
  const asStrings = (value: unknown) => Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : undefined
  const failureView = presentFailure({
    error: rawFailure,
    error_code: project.error_code,
    upstream_error_type: upstreamType,
    failure_stage: indexed.failure_stage || mirrored.failure_stage,
    phase: indexed.analysis_phase || mirrored.analysis_phase,
    preservedCount,
    connectionCount,
    llm_calls: Number.isFinite(requestCount) ? requestCount : undefined,
    billable_calls_before_failure: Number.isFinite(billableCount) ? billableCount : undefined,
    secondary_error_codes: asStrings(indexed.secondary_error_codes ?? mirrored.secondary_error_codes),
    secondary_upstream_error_types: asStrings(indexed.secondary_upstream_error_types ?? mirrored.secondary_upstream_error_types),
    secondary_failure_stages: asStrings(indexed.secondary_failure_stages ?? mirrored.secondary_failure_stages),
  })
  const weakLocalTimeline = weakLocalTimelineFailure(failureText || failureView.reason, project.error_code)

  const studioStatus = indexed.studio_generation_status || mirrored.studio_generation_status
  const handleRetry = async (opts?: { silent?: boolean }) => {
    if (retryLock.current) return
    retryLock.current = true
    setIsRetrying(true)
    setRetryError('')
    try {
      if (isManaged || studioStatus) await studioApi.retry(project.id, { scope: 'project', retry_kind: 'same' })
      else if (project.status === 'pending') await projectApi.startProcessing(project.id)
      else await projectApi.retryProcessing(project.id)
      if (!opts?.silent) await onRetry?.(project.id)
    } catch (error) {
      if (!opts?.silent) setRetryError(t(errorText(error)))
    } finally {
      retryLock.current = false
      setIsRetrying(false)
    }
  }

  const openSettings = () => navigate('/settings?section=analysis')
  const openSwitchDialog = () => {
    if (!onSwitchAndRetry) return
    if (switchOptions && switchOptions.length) { setSwitchOpen(true); return }
    // A recommended name is not a selected connection. The user picks one in settings.
    openSettings()
  }
  const confirmSwitch = async (choice: { connectionId: string; model: string }) => {
    if (retryLock.current || !onSwitchAndRetry) return
    retryLock.current = true
    setIsRetrying(true)
    try { await onSwitchAndRetry(project.id, choice) }
    finally { retryLock.current = false; setIsRetrying(false); setSwitchOpen(false) }
  }

  const runPrimary = async (action: PrimaryAction) => {
    if (retryLock.current) return
    if (action.id === 'view_results') { navigate(`/project/${project.id}`); return }
    if (action.id === 'settings' || action.id === 'install_transcription' || action.id === 'quota_check') {
      navigate(action.destination || '/settings?section=analysis')
      return
    }
    if (action.id === 'browser') { navigate(stageBrowserCookieRecovery(project.source_url)); return }
    if (action.id === 'change_video') { onChangeVideo?.(); return }
    if (action.id === 'switch_model') { openSwitchDialog(); return }
    await handleRetry()
  }

  const openProject = () => {
    if (awaitingConfirmation) {
      // Studio resolves initial imports vs. remakes from the persisted staging flag.
      navigate(isManaged ? `/project/${project.id}` : `/import/${project.id}`)
      return
    }
    if (!isManaged && project.status === 'pending') {
      acToast.warning(t("가져오는 중입니다. 완료 후 상세 정보를 확인하세요."))
      return
    }
    if (!isManaged && project.status === 'processing') {
      acToast.warning(t("처리가 완료된 후 프로젝트를 여세요."))
      return
    }
    if (onClick) onClick()
    else navigate(`/project/${project.id}`)
  }

  const failed = normalizedStatus === 'failed'
  const isManagedRunning = isManaged && project.status === 'processing' && !awaitingConfirmation && !failed
  const primary = weakLocalTimeline && switchOptions?.length && !preservedCount
    ? { id: 'switch_model', label: '전환 후 다시 시도' } as const
    : failureView.primary
  const completedCountLabel = (() => {
    if (normalizedStatus !== 'completed') return null
    const draftCount = project.settings?.studio_draft_count || project.processing_config?.studio_draft_count || 0
    const outputCount = isVisual ? draftCount : (draftCount || project.total_clips || 0)
    if (!isVisual && outputCount <= 0) return null
    return isVisual ? t('영상 초안: {{count}}개', { count: draftCount }) : t('완성 영상: {{count}}', { count: outputCount })
  })()

  return (
    <>
      <article
        className={`ac-card ac-project-card${failed ? ' ac-project-card--failed' : ''}${isManagedRunning ? ' ac-project-card--running' : ''}`}
        onClick={!failed ? openProject : undefined}
        style={!failed ? { cursor: 'pointer' } : undefined}
      >
        <div className="ac-card-thumb">
          <div className="ac-card-thumb-media" style={{ backgroundImage: videoThumbnail ? `url(${videoThumbnail})` : undefined }} />
          {(!failed || !weakLocalTimeline) && (
            <button type="button" className="ac-project-open" aria-label={project.name} onClick={(e) => { e.stopPropagation(); openProject() }}>
              {!videoThumbnail && !isManagedRunning && !thumbnailLoading && <Icon.Play size={30} />}
              {thumbnailLoading && <span className="ac-project-thumb-shimmer" aria-label={t("썸네일 생성 중…")} />}
            </button>
          )}
          {isManagedRunning && (
            <div className="ac-project-thumb-veil" aria-hidden="true">
              <span className="ac-project-thumb-pill ac-mono">
                {liveProgress && !liveProgress.indeterminate ? `${Math.max(0, Math.min(99, Math.round(liveProgress.percent)))}% · ` : ''}
                {liveProgress?.label ? t(liveProgress.label) : t('미디어 준비')}
              </span>
              <div className={`ac-thumb-progress-track${(!liveProgress || liveProgress.indeterminate) ? ' is-indeterminate' : ''}`}>
                <div
                  className="ac-thumb-progress-fill"
                  style={liveProgress && !liveProgress.indeterminate ? { width: `${Math.max(4, Math.min(99, Math.round(liveProgress.percent)))}%` } : undefined}
                />
              </div>
            </div>
          )}
          <div className="ac-project-tags">
            {isExample && <span className="ac-tag ac-tag--sans">{t("예시")}</span>}
            {project.video_category && project.video_category !== 'default' && <span className="ac-tag ac-tag--sans">{getCategoryInfo(project.video_category)}</span>}
          </div>
          {completedCountLabel && (
            <span className="ac-project-count-pill ac-mono">{completedCountLabel}</span>
          )}
        </div>
        <div
          className="ac-card-body"
          onClick={!failed ? openProject : undefined}
          style={!failed ? { cursor: 'pointer' } : undefined}
        >
          {failed ? (
            <div className="ac-failure-heading">
              <h3 className="ac-card-title" title={project.name}>{project.name}</h3>
              <StatusDot tone="error" label={t("처리 실패")} />
            </div>
          ) : (
            <button type="button" className="ac-project-title" onClick={(e) => { e.stopPropagation(); openProject() }} title={project.name}>
              <span className="ac-card-title">{project.name}</span>
            </button>
          )}
          {normalizedStatus !== 'failed' && awaitingConfirmation && (
            <div className="ac-project-status" onClick={(e) => e.stopPropagation()}><StatusDot tone="muted" label={t("제작 유형 확인 대기")} /><Btn size="sm" onClick={openProject}>{t("제안 보기")}</Btn></div>
          )}
          {failed && (
            <div className="ac-failure-summary" role="alert">
              <p className="ac-failure-reason">{t(failureView.brief, failureView.briefValues)}</p>
              {weakLocalTimeline && replacement?.displayName && <p className="ac-project-weak-suggest">{suggestLine(replacement.displayName)}</p>}
              {preservedCount > 0 && <p className="ac-failure-outcome">{t(failureView.outcome, { count: preservedCount })}</p>}
            </div>
          )}
          {retryError && <p className="studio-error" role="alert">{retryError}</p>}
          {failed ? (
            <div className="ac-card-foot">
              <div className="ac-failure-actions" aria-busy={isRetrying}>
                {primary && <Btn variant="cta" size="sm" loading={isRetrying} onClick={() => runPrimary(primary)}>{t(primary.label)}</Btn>}
                {primary?.id === 'view_results' && <Btn variant="text" size="sm" disabled={isRetrying} onClick={() => runPrimary(failureView.recovery)}>{t(failureView.recovery.label)}</Btn>}
                {primary?.id !== 'view_results' && failureView.briefValues && onChangeVideo && <Btn variant="text" size="sm" onClick={onChangeVideo}>{t("다른 동영상 사용")}</Btn>}
              </div>
              <div className="ac-failure-meta">
                <time className="meta" dateTime={project.created_at}>{dayjs(project.created_at).fromNow()}</time>
                <Dropdown trigger={['click']} placement="bottomRight" menu={{ items: [
                  { key: 'details', label: t('상세 보기'), onClick: () => setDiagnoseOpen(true) },
                  { key: 'diagnostics', label: t('진단 보내기'), onClick: () => setDiagnosticsOpen(true) },
                  { key: 'feedback', label: t('피드백'), onClick: () => setFeedbackOpen(true) },
                  { type: 'divider' },
                  { key: 'delete', label: t('삭제'), danger: true, onClick: () => setDeleteOpen(true) },
                ] }}>
                  <button type="button" className="ac-failure-more" aria-label={t('더 많은 옵션')} title={t('더 많은 옵션')}>···</button>
                </Dropdown>
              </div>
            </div>
          ) : isManagedRunning ? (
            <div onClick={(e) => e.stopPropagation()}>
              <ProjectCardProgress
                compact
                projectId={project.id}
                active={isManagedRunning}
                createdAtLabel={dayjs(project.created_at).fromNow()}
                onProgressView={setLiveProgress}
                onStopped={() => { void onRetry?.(project.id) }}
              />
            </div>
          ) : (
            <div className="ac-project-meta-row" onClick={(e) => e.stopPropagation()}>
              <div className="ac-project-meta-left">
                {!awaitingConfirmation && (
                  <UnifiedStatusBar projectId={project.id} status={normalizedStatus} downloadProgress={progressPercent} />
                )}
                {!awaitingConfirmation && <span className="ac-project-meta-sep" aria-hidden="true">·</span>}
                <time className="ac-project-meta-time" dateTime={project.created_at}>{dayjs(project.created_at).fromNow()}</time>
              </div>
              <div className="ac-card-actions ac-project-card-actions">
                {workbenchOn && normalizedStatus === 'completed' && (
                  <Btn
                    variant="text"
                    size="sm"
                    onClick={() => navigate(`/project/${project.id}/studio`)}
                    title={t('studio.workbench.open_workbench')}
                  >
                    {t('studio.workbench.view_studio')}
                  </Btn>
                )}
                {(normalizedStatus === 'processing' || normalizedStatus === 'importing') && !isManaged && <Btn variant="text" size="sm" loading={isRetrying} onClick={() => handleRetry()} title={t("작업 다시 제출")}><Icon.Refresh /></Btn>}
                <button
                  type="button"
                  className="ac-project-delete-btn"
                  onClick={() => setDeleteOpen(true)}
                  title={t("삭제")}
                  aria-label={t("삭제")}
                >
                  <Icon.Trash size={14} />
                </button>
              </div>
            </div>
          )}
        </div>
      </article>
      <Dialog open={deleteOpen} onClose={() => setDeleteOpen(false)} title={t("이 프로젝트를 삭제할까요?")} description={t("이 작업은 되돌릴 수 없습니다")}
        footer={<div className="right"><Btn onClick={() => setDeleteOpen(false)}>{t("취소")}</Btn><Btn variant="danger" onClick={() => { setDeleteOpen(false); onDelete(project.id) }}>{t("확인")}</Btn></div>} />
      <FeedbackDialog open={feedbackOpen} onClose={() => setFeedbackOpen(false)} context={failureContext} />
      <DiagnosticsDialog open={diagnosticsOpen} onClose={() => setDiagnosticsOpen(false)} projectId={project.id} />
      <DiagnosePanel open={diagnoseOpen} onClose={() => setDiagnoseOpen(false)} info={{ error: rawFailure, error_code: project.error_code, upstream_error_type: upstreamType, failure_stage: project.processing_config?.failure_stage || project.settings?.failure_stage, llm_calls: Number.isFinite(requestCount) ? requestCount : undefined, billable_calls_before_failure: Number.isFinite(billableCount) ? billableCount : undefined }} reason={failureView.reason} onSettings={destination => navigate(destination)} />
      <SwitchModelDialog
        open={switchOpen}
        options={switchOptions || []}
        busy={isRetrying}
        onClose={() => setSwitchOpen(false)}
        onConfirm={(choice) => void confirmSwitch(choice)}
      />
    </>
  )
}

export default ProjectCard

import { useTranslation } from 'react-i18next'
import { getLocale, t } from '../../i18n'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Project } from '../../store/useProjectStore'
import { Btn, Section, Dialog, fmtDuration } from '../../ui'
import { studioApi, errorText } from './api'
import StudioTranscriptionRecovery, { type RecoveryTrigger } from './StudioTranscriptionRecovery'
import { sourceFailure } from './importReadiness'
import { browserCookieRecovery, stageBrowserCookieRecovery } from './browserCookieRecovery'
import { diagnoseInsteadOfRetry, pageFailureAction, presentedFailure, RECHARGE_LABEL, receiptFailureInfo } from './failureAction'
import { countPreservedResults, presentFailure, resolveFailureCause } from './failurePresentation'
import { openExternalLink } from '../../utils/externalLinks'
import { trackSponsorLinkOpened } from '../../analytics/events'
import { hasTrackingParam } from '../../analytics/trackingUrl'
import DiagnosePanel from './DiagnosePanel'
import SwitchModelDialog from './SwitchModelDialog'
import { listSwitchModelOptions, usableConnectionCount } from './switchModelOptions'
import { modelSettingsApi, type ModelSettings } from '../settings/modelSettingsApi'
import { forSave } from '../settings/modelSettingsLogic'
import { syncFollowingCover } from '../settings/modelDefaults'
import { displayedProgress, studioRunProgress } from './studioProgress'
import { recordSuccess } from './etaModel'
import { settingsReturnUrl } from './settingsReturn'
import { useWorkspace } from './useWorkspace'
import { Scene, Draft, type OutputVariant } from './types'
import ExportHistory from './ExportHistory'
import PlanEditDialog from './PlanEditDialog'
import PlanSummary from './PlanSummary'
import DraftResultCard from './DraftResultCard'
import OutputVariantCard from './OutputVariantCard'
import BatchScheduleDrawer from '../publish/BatchScheduleDrawer'
import { platformLabel } from './platformLabel'
import { flagAssigned, flagEnabled } from '../../analytics/flags'
import { trackLegacyEntry } from '../../analytics/studio'
import { workflow } from '../../analytics/observer'
import { legacyEntrypointsHidden } from './legacyEntrypoints'
import { clearCompletionBadge, subscribeCompletionNotice, type NoticeKind } from './noticeRuntime'
import { noticeCopy } from './completionNotice'
import { dismissMorePlatformBanner, morePlatformBannerSeen, suggestAnotherPlatform } from './platformMemory'
import { followOutputLeave } from './overrides'
import FailureHint from '../diagnostics/FailureHint'
import { nextLiveFailure } from '../diagnostics/failureHintPolicy'

import './studio.css'
import './quick-output.css'

const REPLAY_SOURCE_LABELS: Record<string, string> = {
  obs: 'OBS Studio',
  twitch_archive: 'Twitch',
  twitch_file: 'Twitch',
  youtube_file: 'YouTube',
  kick_file: 'Kick',
  discord_file: 'Discord',
}

function GameplayReview({ projectId, variants, drafts }: { projectId: string; variants: OutputVariant[]; drafts: Draft[] }) {
  const navigate = useNavigate()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [failedVideo, setFailedVideo] = useState('')
  const playable = variants.filter(variant => variant.status === 'completed' && variant.render_job_id)
  // Group variants by draft so Next/Previous moves between distinct highlight moments
  // instead of making the user watch the same clip once per selected platform.
  const groups: { draftId: string; items: OutputVariant[] }[] = []
  for (const variant of playable) {
    const group = groups.find(item => item.draftId === variant.draft_id)
    if (group) group.items.push(variant)
    else groups.push({ draftId: variant.draft_id, items: [variant] })
  }
  const groupIndex = groups.findIndex(group => group.items.some(item => item.id === selectedId))
  const activeGroup = groups[groupIndex]
  const selected = activeGroup?.items.find(item => item.id === selectedId)
  const draft = selected && drafts.find(item => item.id === selected.draft_id)
  const title = selected?.post?.title || draft?.title || t('하이라이트')
  const sourceScenes = draft?.revision === selected?.draft_revision ? draft?.scenes : undefined
  const choose = (id: string) => {
    setFailedVideo('')
    setSelectedId(id)
  }
  if (!groups.length) return null
  return <>
    <Btn size="sm" onClick={event => {
      event.currentTarget.closest('.studio-results')?.querySelectorAll('video').forEach(video => video.pause())
      choose(groups[0].items[0].id)
    }}>{t('게임 하이라이트 검토')}</Btn>
    {selected?.render_job_id && <Dialog open onClose={() => setSelectedId(null)} title={title}
      description={`${groupIndex + 1} / ${groups.length} · ${platformLabel(selected.strategy_id)}`}
      footer={<div className="studio-actions">
        {groups.length > 1 && <>
          <Btn disabled={groupIndex === 0} onClick={() => choose(groups[groupIndex - 1].items[0].id)}>{t('이전 클립')}</Btn>
          <Btn disabled={groupIndex === groups.length - 1} onClick={() => choose(groups[groupIndex + 1].items[0].id)}>{t('다음 클립')}</Btn>
        </>}
        {draft && <Btn onClick={() => navigate(`/project/${projectId}/studio/${draft.id}?variant=${encodeURIComponent(selected.id)}`)}>{t('미리보기 및 수정')}</Btn>}
      </div>}>
      {activeGroup && activeGroup.items.length > 1 && <div className="studio-actions" style={{ marginBottom: 8 }}>
        {activeGroup.items.map(variant => <Btn key={variant.id} size="sm" variant={variant.id === selected.id ? 'cta' : undefined}
          onClick={() => choose(variant.id)}>{platformLabel(variant.strategy_id)}</Btn>)}
      </div>}
      <video key={selected.render_job_id} className="studio-source-video" controls playsInline preload="metadata"
        aria-label={title} src={studioApi.video(projectId, selected.render_job_id)} onError={() => setFailedVideo(selected.id)} />
      {failedVideo === selected.id && <p role="alert">{t('이 클립은 플레이어에서 디코딩할 수 없습니다. 다운로드한 뒤 시스템 플레이어로 여세요.')}</p>}
      {!!sourceScenes?.length && <p className="studio-muted">{t('원본 영상')} · {sourceScenes.map(scene => `${fmtDuration(scene.start)}–${fmtDuration(scene.end)}`).join(' / ')}</p>}
    </Dialog>}
  </>
}

export default function StudioResults({ project, onReload }: { project: Project; onCreateCollection?: () => void; onReload: () => void }) {
  useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const resumeAfterSettings = new URLSearchParams(location.search || '').get('continue') === '1'
  const {workspace,error,loading,loaded,refresh} = useWorkspace(project.id)
  const [remaking, setRemaking] = useState<{ platforms?: string[] } | null>(null)
  const [history, setHistory] = useState(false)
  const [batchOpen, setBatchOpen] = useState(false)
  const [busy,setBusy] = useState('')
  const busyRef = useRef('')
  const [actionError,setActionError] = useState('')
  const [preview,setPreview] = useState<Scene|null>(null)
  const [exporting,setExporting] = useState<Draft|null>(null)
  const [aiSettings, setAiSettings] = useState<ModelSettings | null>(null)
  useEffect(() => {
    let live = true
    modelSettingsApi.get().then(v => { if (live) setAiSettings(v) }).catch(() => { if (live) setAiSettings(null) })
    return () => { live = false }
  }, [])
  const goal = project.settings?.creative?.goal || project.processing_config?.creative?.goal || 'content'
  const visual = goal !== 'content'
  const sourceDuration=workspace.plan?.source_duration ?? workspace.analysis?.coverage?.duration
  const managed = visual || !!project.settings?.smart_import || !!project.processing_config?.smart_import
  const automatic = !!workspace.generation?.auto_start
  const variants = workspace.output_variants || []
  const variantDraftIds = new Set(variants.map(v => v.draft_id).filter(Boolean))
  const shortHighlightsOnly = workspace.generation?.status === 'partial'
    && workspace.generation?.error_code === 'validation'
    && (workspace.generation?.completed_variant_count ?? 0) === 0
    && (workspace.drafts.length > 0 || workspace.events.length > 0)
  const standaloneDrafts = (!automatic || variants.length === 0 || shortHighlightsOnly)
    ? workspace.drafts.filter(d => !variantDraftIds.has(d.id))
    : []
  const showDraftList = standaloneDrafts.length > 0 || (!automatic && variants.length > 0)
  const visibleStandaloneDrafts = showDraftList ? standaloneDrafts : []
  const completedExportCount = (workspace.jobs || []).filter(j => j.status === 'completed').length
  const resultCount = variants.length > 0
    ? (automatic && !shortHighlightsOnly ? variants.length : variants.length + standaloneDrafts.length)
    : standaloneDrafts.length
  const sourceCount = workspace.events.length
  const hideLegacy = legacyEntrypointsHidden(flagEnabled('hide_legacy_entrypoints'), managed || automatic)
  const noteLegacy = (action: 'plan_adjust' | 'export_confirm') => trackLegacyEntry({ legacy_action: action }, flagAssigned('hide_legacy_entrypoints'))
  const taskFailed = workspace.analysis?.status === 'failed' || workspace.generation?.status === 'failed'
  const seenStatus = useRef<Record<string, string>>({})
  const [liveFailure, setLiveFailure] = useState(false)
  useEffect(() => {
    const step = nextLiveFailure(seenStatus.current, [{ id: project.id, status: taskFailed ? 'failed' : 'running' }])
    seenStatus.current = step.previous
    if (step.failed) setLiveFailure(true)
  }, [project.id, taskFailed])
  const failedCode = workspace.analysis?.error_code || workspace.generation?.error_code
  const sourceUnusable = workspace.analysis?.status === 'failed' && sourceFailure(failedCode)
  const cookieRecovery = workspace.analysis?.status === 'failed' && browserCookieRecovery(failedCode, workspace.analysis?.error)
  // the generation status covers this round only; earlier rounds' failures stay listed (count from settle)
  const notRedone = workspace.generation?.not_redone_failed_count || 0
  const attemptId = workspace.generation?.attempt_id
  const fallbackCount = workspace.attempts?.find(receipt => receipt.attempt_id === attemptId)?.summary?.packaging_fallback_count
  const incompletePackaging = (workspace.generation?.status === 'completed' || workspace.generation?.status === 'partial') &&
    (attemptId ? typeof fallbackCount === 'number' && fallbackCount > 0 : workspace.output_variants?.some(variant =>
      variant.status === 'completed' && workspace.drafts.some(draft =>
        draft.id === variant.draft_id && draft.revision === variant.draft_revision && draft.packaging?.fallback)))
  const outputStatus = workspace.generation?.status === 'completed' && notRedone > 0 ? t('이번 재실행이 완료되었습니다. 이전에 완료되지 않은 버전 {{count}}개를 다시 시도할 수 있습니다.', { count: notRedone })
    : workspace.generation?.status === 'completed' ? t(incompletePackaging ? '내보내기 완료 · 다운로드 가능' : '고른 플랫폼용 완성본이 준비됐습니다.')
    : shortHighlightsOnly ? t('짧은 하이라이트만 찾았습니다. 아래 소스 클립 목록에서 이어서 편집할 수 있습니다.')
    : workspace.generation?.status === 'partial' ? t('일부 영상이 완성됐습니다. 남은 버전은 나중에 다시 시도할 수 있습니다.')
      : workspace.generation?.status === 'failed' ? t(sourceUnusable ? '이 소스는 사용할 수 없습니다' : '제작이 완료되지 않았습니다') : t('AI가 고른 플랫폼에 맞춰 영상을 만들고 있습니다.')
  const generationDescription = incompletePackaging ? `${outputStatus} ${t('일부 스타일 요소를 생성하지 못했습니다. 아래 영상에서 세부 정보를 확인하세요.')}` : outputStatus
  const variantDraft = (draftId: string) => workspace.drafts.find(draft => draft.id === draftId)
  const variantJob = (jobId?: string) => workspace.jobs.find(job => job.job_id === jobId)
  const latest = useRef(workspace)
  latest.current = workspace
  const [doneNote, setDoneNote] = useState<NoticeKind | null>(null)
  useEffect(() => subscribeCompletionNotice((key, kind) => {
    if (key === project.id) setDoneNote(kind)
  }), [project.id])
  useEffect(() => {
    const clear = () => { if (document.visibilityState === 'visible') void clearCompletionBadge() }
    window.addEventListener('focus', clear)
    document.addEventListener('visibilitychange', clear)
    const stopLeave = followOutputLeave(project.id, () => {
      const current = latest.current
      return {
        createdAt: current.generation?.created_at,
        status: current.generation?.status,
        completed: (current.output_variants || []).filter(item => item.status === 'completed').length,
      }
    })
    return () => {
      window.removeEventListener('focus', clear)
      document.removeEventListener('visibilitychange', clear)
      stopLeave()
    }
  }, [project.id])
  // A retry whose response was lost is still watched: the open generation attempt on the snapshot is the source.
  useEffect(()=>{workflow.adoptOpenAttempt(project.id, workspace)},[project.id, workspace.attempts])
  useEffect(() => {
    const status = workspace.analysis?.status
    if (status === 'awaiting_confirmation' || (status && status !== 'running' && project.status !== 'completed')) onReload()
  }, [workspace.analysis?.status])
  const [asrRecovery, setAsrRecovery] = useState<RecoveryTrigger | null>(null)
  const isAsrRecoveryCode = (code?: string | null) => !!code && [
    'whisper_not_installed',
    'whisper_install_failed',
    'whisper_model_missing',
    'whisper_model_failed',
    'whisper_installing',
    'whisper_model_downloading',
  ].includes(code)
  const openAsrRecovery = (code: string, fresh?: boolean) => setAsrRecovery(prev => ({ code, seq: (prev?.seq || 0) + 1, fresh }))
  const act = async (key: string, fn:()=>Promise<void>, opts?: { fresh?: boolean }) => {
    if (busyRef.current) return
    busyRef.current = key
    setBusy(key);setActionError('');try{await fn();refresh()}catch(e){
      const detail = (e as { response?: { data?: { detail?: { code?: string } } } })?.response?.data?.detail
      const code = typeof detail?.code === 'string' ? detail.code : null
      if (isAsrRecoveryCode(code)) openAsrRecovery(code as string, opts?.fresh)
      else setActionError(t(errorText(e)))
    }finally{busyRef.current = '';setBusy('')}
  }
  const [progressNow, setProgressNow] = useState(() => Date.now())
  const progressRun = workspace.analysis?.status === 'running' || workspace.jobs.some(job => job.status === 'queued' || job.status === 'running')
  useEffect(() => {
    if (!progressRun) return
    const timer = window.setInterval(() => setProgressNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [progressRun])
  const progressFloor = useRef(0)
  const progressKey = `${project.id}:${workspace.analysis?.run_id || ''}:${workspace.analysis?.status || ''}`
  const progressKeySeen = useRef(progressKey)
  if (progressKeySeen.current !== progressKey) {
    progressKeySeen.current = progressKey
    progressFloor.current = 0
  }
  const progressRaw = studioRunProgress({
    analysis: workspace.analysis,
    generation: workspace.generation,
    jobs: workspace.jobs,
    source_duration_sec: typeof sourceDuration === 'number' ? sourceDuration : null,
    concurrency: 1,
  }, progressNow)
  const progressShown = progressRaw && displayedProgress(progressRaw, progressFloor.current)
  if (progressShown) progressFloor.current = progressShown.floor
  const progress = progressShown?.view ?? null
  const etaPosted = useRef('')
  useEffect(() => {
    const initial = progress?.etaInitialMin
    const attempt = workspace.generation?.attempt_id || workspace.analysis?.run_id || ''
    if (!initial || !attempt || etaPosted.current === attempt) return
    etaPosted.current = attempt
    void studioApi.reportEta(project.id, initial).catch(() => undefined)
  }, [progress?.etaInitialMin, workspace.generation?.attempt_id, workspace.analysis?.run_id, project.id])
  const observedActiveRun = useRef(false)
  useEffect(() => {
    const status = workspace.generation?.status
    if (status === 'screening' || status === 'production' || status === 'rendering' || workspace.analysis?.status === 'running') {
      observedActiveRun.current = true
      return
    }
    if (!observedActiveRun.current) return
    if (status !== 'completed' && status !== 'partial') return
    const provider = workspace.generation?.provider || workspace.analysis?.provider
    const sourceMin = typeof sourceDuration === 'number' && sourceDuration > 0 ? sourceDuration / 60 : 0
    const started = workspace.generation?.created_at || workspace.analysis?.created_at
    const stamp = workspace.generation?.attempt_id || started || ''
    if (!provider || !(sourceMin > 0) || !started || !stamp) return
    const storageKey = `autoclip.eta.recorded.${project.id}`
    try { if (sessionStorage.getItem(storageKey) === stamp) return } catch { /* ignore */ }
    const elapsed = Math.max(0, (Date.now() - Date.parse(started)) / 1000)
    if (!(elapsed > 0)) return
    try { sessionStorage.setItem(storageKey, stamp) } catch { /* ignore */ }
    recordSuccess({ provider, source_min: sourceMin, elapsed_sec: elapsed })
  }, [workspace.generation?.status, workspace.generation?.attempt_id, workspace.generation?.provider, workspace.generation?.created_at, workspace.analysis?.status, workspace.analysis?.provider, workspace.analysis?.created_at, sourceDuration, project.id])

  const billable = Math.max(workspace.analysis?.billable_calls_before_failure || 0, workspace.generation?.billable_calls_before_failure || 0)
  const switchOptions = listSwitchModelOptions(aiSettings, {
    connectionId: aiSettings?.analysis?.connection_id,
    model: aiSettings?.analysis?.model,
  })
  const [diagnoseOpen, setDiagnoseOpen] = useState(false)
  const [switchOpen, setSwitchOpen] = useState(false)
  const receiptCause = receiptFailureInfo(workspace.attempts, workspace.analysis?.run_id)
  const resolvedCause = resolveFailureCause({
    analysis: workspace.analysis,
    generation: workspace.generation,
    receipt: receiptCause,
  })
  const completedVariants = (workspace.output_variants || []).filter(item => item.status === 'completed')
  const failedVariants = (workspace.output_variants || []).filter(item => item.status === 'failed')
  const canResumeFailedVariants = failedVariants.length > 0 && !progressRun
  const representedJobs = new Set(completedVariants.map(item => item.render_job_id).filter(Boolean))
  const preservedCount = countPreservedResults({
    drafts: workspace.drafts?.length,
    completedVariants: completedVariants.length,
    clips: project.clips?.length,
    collections: project.collections?.length,
    completedJobs: (workspace.jobs || []).filter(job => job.status === 'completed' && !representedJobs.has(job.job_id)).length,
  })
  const presented = presentFailure({
    ...resolvedCause,
    error: resolvedCause.error || workspace.analysis?.error,
    preservedCount,
    connectionCount: usableConnectionCount(aiSettings),
  })
  const detailView = resumeAfterSettings && presented.primary && (presented.primary.id === 'settings' || presented.primary.id === 'quota_check' || presented.primary.id === 'install_transcription')
    ? { ...presented, primary: { id: 'retry_production' as const, label: '이번 제작을 다시 시도' } }
    : presented
  const activeAnalysisConnection = aiSettings?.connections?.find(c => c.id === aiSettings?.analysis?.connection_id)
  const genHost = (workspace.generation as { base_url_host?: string } | undefined)?.base_url_host
  const analysisHost = (workspace.analysis as { base_url_host?: string } | undefined)?.base_url_host
  const failureInfo = {
    ...resolvedCause,
    error: resolvedCause.error || workspace.analysis?.error,
    base_url_host: genHost || analysisHost || activeAnalysisConnection?.base_url || null,
  }
  const failureBilling = presentedFailure(failureInfo, detailView.reason).billing
  const rawFailureAction = pageFailureAction(failureInfo)
  const rechargeUrl = preservedCount === 0 && detailView.primary?.id === 'quota_check' && rawFailureAction.kind === 'recharge' && /^https?:\/\//i.test(rawFailureAction.destination || '')
    ? (rawFailureAction.destination as string)
    : ''
  const rechargeLabel = (() => {
    if (rawFailureAction.kind === 'recharge' && rawFailureAction.sponsor && rawFailureAction.displayName) {
      const translated = t('quota.recharge_provider', { name: rawFailureAction.displayName })
      return translated === 'quota.recharge_provider' ? (rawFailureAction.label || RECHARGE_LABEL) : translated
    }
    return t(rawFailureAction.kind === 'recharge' ? (rawFailureAction.label || RECHARGE_LABEL) : RECHARGE_LABEL)
  })()
  const showSponsorRechargeHint = Boolean(rechargeUrl && rawFailureAction.kind === 'recharge' && rawFailureAction.sponsor)
  const isRetryPrimary = preservedCount === 0 && (detailView.primary?.id === 'retry' || detailView.primary?.id === 'retry_production')
  const resumePoint = isRetryPrimary && workspace.resume_point?.point && workspace.resume_point.point !== 'none'
    ? workspace.resume_point
    : null
  const escalateDiagnose = isRetryPrimary && diagnoseInsteadOfRetry(workspace.generation?.repeat_failure)
  const switchModelAndRetry = async (choice: { connectionId: string; model: string }) => {
    if (!aiSettings) return
    const saved = await modelSettingsApi.save(forSave(syncFollowingCover(aiSettings, {
      ...aiSettings,
      analysis: {
        connection_id: choice.connectionId,
        model: choice.model,
        capability: aiSettings.analysis?.capability || 'auto',
        model_source: 'user',
      },
    })), forSave(aiSettings))
    setAiSettings(saved)
    await studioApi.retry(project.id, { retry_kind: 'switch_model' })
  }
  const genDone = workspace.generation?.status === 'completed' || workspace.generation?.status === 'partial'
  const [bannerDismissed, setBannerDismissed] = useState(false)
  const showMorePlatform = automatic && genDone && !bannerDismissed && !morePlatformBannerSeen()
  const usedFirstWindow = Boolean(workspace.plan?.overrides?.source_window)
  const [showFullImportTip, setShowFullImportTip] = useState(() => genDone && usedFirstWindow)
  useEffect(() => {
    if (!genDone) return
    if (usedFirstWindow) setShowFullImportTip(true)
  }, [genDone, workspace.generation?.status, usedFirstWindow])
  const alreadyPlatforms = [...new Set([...(workspace.generation?.requested_platforms || []), ...variants.map(v => v.strategy_id)])]
  const morePlatformId = suggestAnotherPlatform(getLocale(), alreadyPlatforms)
  const morePlatformLabel = morePlatformId === 'xiaohongshu' ? t('Xiaohongshu')
    : morePlatformId === 'youtube_shorts' ? 'Shorts'
    : platformLabel(morePlatformId)
  const openRemake = (platforms?: string[]) => {
    dismissMorePlatformBanner()
    setBannerDismissed(true)
    setRemaking({ platforms })
  }
  const canRemake = loaded && workspace.analysis?.status !== 'awaiting_confirmation'
    && (automatic ? genDone : (managed && (!hideLegacy || variants.length > 0)))
  return <div className="studio-results">
    <FailureHint active={liveFailure} project={project} />
    {doneNote && <p className="studio-done-note ac-results-mist" role="status">{t(noticeCopy(doneNote))}</p>}
    {showFullImportTip && genDone && usedFirstWindow && <div className="studio-more-platform ac-results-mist" role="status" data-testid="t2-full-import-tip">
      <p className="studio-muted">{t('설정이 괜찮아요. 전체 영상을 다시 가져올 수 있어요')}</p>
      <div className="studio-actions">
        <Btn size="sm" variant="cta" onClick={() => { setShowFullImportTip(false); navigate('/') }}>{t('전체 다시 가져오기')}</Btn>
        <Btn size="sm" variant="text" onClick={() => setShowFullImportTip(false)}>{t('알겠습니다')}</Btn>
      </div>
    </div>}
    {remaking && <PlanEditDialog remake projectId={project.id} plan={workspace.plan}
      initialPlatforms={remaking.platforms} existingPlatforms={alreadyPlatforms}
      onClose={() => setRemaking(null)}
      onSubmitted={() => { setRemaking(null); refresh() }} />}
    {(managed || !!workspace.plan) && !automatic && workspace.analysis?.status === 'awaiting_confirmation' && workspace.plan &&
      <PlanSummary key={workspace.plan.id} projectId={project.id} plan={workspace.plan} remake
        status={workspace.analysis.status} onChanged={refresh} />}
    {automatic && workspace.generation?.skipped?.map(item=><p key={item.strategy_id} className="studio-output-hint">{t('{{platform}} 버전은 만들지 않았습니다: {{reason}}', { platform: platformLabel(item.strategy_id), reason: t(item.reason) })}</p>)}
    {!(workspace.analysis?.status==='awaiting_confirmation' && !variants.length && !workspace.drafts.length && !project.clips?.length && !project.collections?.length) && <Section title={t("클립 및 완성 영상")} count={project.clipsIncomplete && !automatic && !showDraftList ? undefined : resultCount} description={[REPLAY_SOURCE_LABELS[workspace.import_source || (workspace.material_origin === 'obs' ? 'obs' : '')], automatic ? ((incompletePackaging || shortHighlightsOnly || (workspace.generation?.status === 'completed' && (workspace.generation?.not_redone_failed_count ?? 0) > 0)) ? generationDescription : undefined) : showDraftList ? (sourceDuration != null ? t('원본 {{duration}}', { duration: fmtDuration(sourceDuration) }) : undefined) : undefined].filter(Boolean).join(' · ') || undefined} right={<div className="studio-actions">
        {automatic && workspace.plan?.content_type === 'gameplay' && <GameplayReview key={project.id} projectId={project.id} variants={variants} drafts={workspace.drafts} />}
        {variants.some(v => v.status === 'completed' && v.render_job_id) && <Btn size="sm" onClick={() => setBatchOpen(true)}>{t('publish.batch.open_btn')}</Btn>}
        {canRemake && <Btn size="sm" disabled={loading || workspace.analysis?.status === 'running'} onClick={() => openRemake(alreadyPlatforms.length ? alreadyPlatforms : [morePlatformId])}>{t('다시 만들기')}</Btn>}
        {!automatic && completedExportCount > 0 && <Btn size="sm" onClick={()=>setHistory(true)}>{t("내보내기 기록")} <span className="ac-mono">{completedExportCount}</span></Btn>}</div>}>
      {progress && <div className="ac-empty studio-processing ac-results-mist">
        <div className="studio-progress" role="progressbar" aria-busy={progress.indeterminate || undefined} aria-valuenow={progress.indeterminate ? undefined : progress.percent} aria-valuemin={progress.indeterminate ? undefined : 0} aria-valuemax={progress.indeterminate ? undefined : 100} aria-valuetext={t(progress.label)}>
          <div className="studio-progress-track"><div className={`studio-progress-fill${progress.indeterminate ? ' studio-progress-fill--busy' : ''}`} style={progress.indeterminate ? undefined : { width: `${progress.percent}%` }} /></div>
          <div className="studio-progress-meta"><span>{t(progress.label)}</span>{!progress.indeterminate && <span className="ac-mono">{progress.percent}%</span>}</div>
        </div>
        {(() => {
          const validElapsed = progress.elapsedMinutes != null && progress.elapsedMinutes <= 180
          const line = [
            !validElapsed ? '' : progress.elapsedMinutes! < 1 ? t('시작 후 1분 미만') : t('약 {{minutes}}분 진행', { minutes: progress.elapsedMinutes }),
            validElapsed && !progress.etaOverrun && progress.etaMin != null ? t('预计还需约 {{minutes}} 分钟', { minutes: progress.etaMin }) : '',
          ].filter(Boolean).join(' · ')
          return line ? <p className="studio-muted">{line}</p> : null
        })()}
        {workspace.analysis?.phase==='screening'&&!automatic ? t("식별 후 제작 유형을 확인하세요. 아직 편집은 시작되지 않았습니다.") : null}
        <div className="studio-actions" style={{ marginTop: 8 }}>
          <Btn size="sm" variant="text" disabled={!!busy} loading={busy === 'cancel-project'} onClick={() => void act('cancel-project', async () => { await studioApi.cancel(project.id); onReload() })}>
            {t('생성 중지')}
          </Btn>
        </div>
      </div>}
      {taskFailed && <div className="ac-failure-summary" role="alert">
        <b>{t(detailView.status)}</b>
        <p className="ac-failure-reason">{detailView.step ? <>{t(detailView.step)}：{t(detailView.reason)}</> : t(detailView.reason)}</p>
        <p className="ac-failure-outcome">{t(detailView.outcome, { count: preservedCount })}</p>
        {failureBilling && <p className="studio-billing">{t(failureBilling)}</p>}
        {showSponsorRechargeHint && <p className="ac-note ac-note--warn" data-testid="quota-recharge-resume-hint">{t('quota.recharge_resume_hint')}</p>}
        <div className="studio-actions">
          {escalateDiagnose && <Btn variant="cta" disabled={!!busy} onClick={() => setDiagnoseOpen(true)}>{t('어디가 잘못됐는지 보기')}</Btn>}
          {detailView.primary && <Btn variant={escalateDiagnose ? undefined : 'cta'} disabled={!!busy} loading={busy==='retry-analysis'} onClick={() => {
            const action = detailView.primary
            if (!action || busy) return
            if (action.id === 'view_results') { document.querySelector('.studio-result-grid')?.scrollIntoView({ block: 'start' }); return }
            if (action.id === 'settings' || action.id === 'quota_check' || action.id === 'install_transcription') { navigate(settingsReturnUrl(action.destination || '/settings?section=analysis', project.id)); return }
            if (action.id === 'browser') { navigate(stageBrowserCookieRecovery(project.source_url)); return }
            if (action.id === 'change_video') { navigate('/'); return }
            if (action.id === 'switch_model') { setSwitchOpen(true); return }
            void act('retry-analysis', async () => { await studioApi.retry(project.id, { retry_kind: 'same' }) })
          }}>{t(resumePoint?.label || detailView.primary.label)}</Btn>}
          {rechargeUrl && <Btn disabled={!!busy} data-testid="studio-quota-recharge-btn" onClick={() => {
            if (rawFailureAction.kind === 'recharge') {
              trackSponsorLinkOpened({
                sponsor: rawFailureAction.provider,
                target: 'register',
                placement: 'settings_model',
                has_tracking_param: hasTrackingParam(rechargeUrl),
              })
            }
            void openExternalLink(rechargeUrl)
          }}>{rechargeLabel}</Btn>}
          {canResumeFailedVariants && detailView.primary?.id === 'view_results' && <Btn variant="cta" disabled={!!busy} loading={busy === 'retry-failed-variants'} onClick={() => void act('retry-failed-variants', async () => { await studioApi.retryFailedVariants(project.id) })}>{t('미완료 렌더링 이어서 하기')}</Btn>}
          {resumePoint && <Btn disabled={!!busy} loading={busy==='retry-fresh'} onClick={() => void act('retry-fresh', async () => { await studioApi.retry(project.id, { retry_kind: 'same', fresh: true }) }, { fresh: true })}>{t('처음부터 다시')}</Btn>}
        </div>
        {!escalateDiagnose && <div className="ac-failure-weak"><Btn variant="text" disabled={!!busy} onClick={() => setDiagnoseOpen(true)}>{t('어디가 잘못됐는지 보기')}</Btn></div>}
      </div>}
      {asrRecovery && <StudioTranscriptionRecovery request={asrRecovery} busy={!!busy} onClose={() => setAsrRecovery(null)} onReady={() => { const fresh = !!asrRecovery.fresh; setAsrRecovery(null); void act(fresh ? 'retry-fresh' : 'retry-analysis', async () => { await studioApi.retry(project.id, fresh ? { retry_kind: 'same', fresh: true } : { retry_kind: 'same' }) }, { fresh }) }} navigate={navigate} />}
      {!taskFailed && canResumeFailedVariants && <div className="studio-more-platform" role="status" data-testid="partial-render-resume">
        <p className="studio-muted">{t('미완료 버전이 {{count}}개 남아 있습니다. 완료된 클립은 보관됩니다.', { count: failedVariants.length })}</p>
        <div className="studio-actions">
          <Btn size="sm" variant="cta" disabled={!!busy} loading={busy === 'retry-failed-variants'} onClick={() => void act('retry-failed-variants', async () => { await studioApi.retryFailedVariants(project.id) })}>{t('미완료 렌더링 이어서 하기')}</Btn>
        </div>
      </div>}
      {error && <div className="ac-empty"><b>{t("영상 초안을 불러오지 못했습니다")}</b>{t(error)}<Btn onClick={refresh}>{t("재시도")}</Btn></div>}
      <div className="ac-grid-3 studio-result-grid">{[...variants].sort((a, b) => Number(a.status === 'on_demand') - Number(b.status === 'on_demand')).map(variant => <OutputVariantCard key={variant.id} projectId={project.id} variant={variant} draft={variantDraft(variant.draft_id)} job={variantJob(variant.render_job_id)} billable={billable > 0} recommendation={{ recommended_template: workspace.generation?.recommended_template, accepted_recommendation: workspace.generation?.accepted_recommendation }} onRetry={()=>act(`retry-${variant.id}`, async()=>{await studioApi.retryOutputVariant(project.id, variant.id)})} onProduce={()=>act(`produce-${variant.id}`, async()=>{await studioApi.produceOutputVariant(project.id, variant.id, variant.strategy_id)})}/>)}{visibleStandaloneDrafts.map(d => <DraftResultCard key={d.id} projectId={project.id} draft={d} jobs={workspace.jobs}
        onEdit={()=>navigate(`/project/${project.id}/studio/${d.id}`)} allowExport={!hideLegacy} onExport={()=>{ noteLegacy('export_confirm'); setExporting(d) }} onHistory={()=>setHistory(true)} />)}</div>
      {project.status!=='processing'&&!project.clipsIncomplete&&!loading&&!error&&!taskFailed&&workspace.generation?.status!=='rendering'&&!variants.length&&!workspace.drafts.length&&!project.clips?.length&&!project.collections?.length&&workspace.analysis?.status!=='running'&&!sourceUnusable&&!cookieRecovery&&<div className="ac-empty"><b>{t("아직 사용 가능한 영상이 없습니다")}</b>{managed?t("다시 시도하거나 제작 계획을 수정하세요."):t("최소 점수를 조정하고 다시 처리하세요.")}</div>}
    </Section>}
    {showMorePlatform && genDone && <div className="studio-more-platform" role="status" data-testid="t1-more-platform">
      <p className="studio-muted">{morePlatformId === 'xiaohongshu' ? t('샤오홍슈 버전도 만들 수 있어요') : morePlatformId === 'youtube_shorts' ? t('Shorts 버전도 만들 수 있어요') : t('{{platform}} 버전도 만들 수 있어요', { platform: morePlatformLabel })}</p>
      <div className="studio-actions">
        <Btn size="sm" variant="cta" onClick={() => openRemake([morePlatformId])}>{t('다시 만들기')}</Btn>
        <Btn size="sm" variant="text" onClick={() => { dismissMorePlatformBanner(); setBannerDismissed(true) }}>{t('알겠습니다')}</Btn>
      </div>
    </div>}
    {actionError&&<p className="studio-error" role="alert">{actionError}</p>}
    {((!automatic && !(variants.length || workspace.drafts.length)) || (automatic && (variants.length === 0 || shortHighlightsOnly) && workspace.events.length > 0)) && (sourceCount > 0 || workspace.analysis?.coverage) && <details className="studio-details studio-source-details" open={workspace.events.length > 0}><summary>{visual ? t('하이라이트 클립') : t('원본 클립')} <span className="ac-mono">{sourceCount}</span></summary>
      {workspace.analysis?.coverage && <p className="studio-muted">{workspace.analysis.coverage.note}</p>}
      {workspace.events.map(e=><div className="studio-source-row" key={e.id}><div><b>{e.label}</b><p className="studio-muted">{t('{{start}}–{{end}}초', { start: (Number.isFinite(e.start) ? e.start : 0).toFixed(1), end: (Number.isFinite(e.end) ? e.end : 0).toFixed(1) })} · {e.evidence}</p></div><div className="studio-actions"><Btn size="sm" onClick={()=>setPreview(e)}>{t("원본 보기")}</Btn><Btn size="sm" disabled={!!busy} loading={busy===e.id} onClick={()=>act(e.id,async()=>{const d=await studioApi.eventDraft(project.id,e.id);navigate(`/project/${project.id}/studio/${d.id}`)})}>{t("새 영상에 사용")}</Btn></div></div>)}
    </details>}
    <ExportHistory projectId={project.id} jobs={workspace.jobs} variants={workspace.output_variants} open={history} onClose={()=>setHistory(false)}/>
    {batchOpen && <BatchScheduleDrawer open={batchOpen} onClose={() => setBatchOpen(false)} projectId={project.id} variants={variants} drafts={workspace.drafts} jobs={workspace.jobs} />}
    <Dialog open={!!preview} title={preview?.label||t("원본 영상")} onClose={()=>setPreview(null)}>{preview&&<video key={preview.id} controls preload="metadata" className="studio-source-video" src={`${studioApi.source(project.id)}#t=${preview.start},${preview.end}`}/>}<p className="studio-muted">{preview?.evidence}</p></Dialog>
    <Dialog open={!!exporting} title={t("영상 내보내기")} onClose={()=>!busy&&setExporting(null)} description={t("현재 초안 설정으로 렌더링하고 완료 후 내보내기 기록에서 다운로드하세요.")} footer={<div className="studio-actions"><Btn disabled={!!busy} onClick={()=>setExporting(null)}>{t("닫기")}</Btn><Btn variant="cta" disabled={!!busy} loading={busy==='export'} onClick={()=>exporting&&act('export',async()=>{await studioApi.export(project.id,exporting.id,exporting.revision, exporting);setExporting(null);setHistory(true)})}>{t("내보내기 확인")}</Btn></div>}><p>{exporting?.title}</p><p className="studio-muted">{exporting?.aspect==='portrait'?t("9:16 세로"):exporting?.aspect==='landscape'?t("16:9 가로"):t("원본 화면 비율")} · MP4 · 30 fps</p>{actionError&&<p className="studio-error">{actionError}</p>}</Dialog>
    <DiagnosePanel open={diagnoseOpen} onClose={() => setDiagnoseOpen(false)} info={{ ...resolvedCause, error: resolvedCause.error || workspace.analysis?.error }} reason={detailView.reason} onSettings={destination => navigate(settingsReturnUrl(destination, project.id))} />
    <SwitchModelDialog open={switchOpen} options={switchOptions} busy={busy==='retry-analysis'} onClose={() => setSwitchOpen(false)} onConfirm={choice => { setSwitchOpen(false); void act('retry-analysis', async () => { await switchModelAndRetry(choice) }) }} />
  </div>
}

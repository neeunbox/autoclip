import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import { useState, useEffect, useRef } from 'react'
import {
  Layout,
  Typography,
  Select,
} from 'antd'
import { useNavigate } from 'react-router-dom'
import ProjectCard from '../components/ProjectCard'
import '../components/ProjectCardProgress.css'
import CreativeImport from '../features/studio/CreativeImport'
import { needsImportConfirmation } from '../features/studio/importRouting'
import FirstRunSetup from '../features/settings/FirstRunSetup'


import { projectApi } from '../services/api'
import { openExample as startExampleProject } from '../features/studio/openExample'
import { modelSettingsApi, type ModelSettings } from '../features/settings/modelSettingsApi'
import { forSave } from '../features/settings/modelSettingsLogic'
import { syncFollowingCover } from '../features/settings/modelDefaults'
import { recommendTimelineReplacement } from '../features/settings/timelineReplacement'
import { analysisProviderId, listSwitchModelOptions, usableConnectionCount } from '../features/studio/switchModelOptions'
import { studioApi } from '../features/studio/api'
import { Btn, Icon, SkeletonGrid, acToast } from '../ui'
import { useSimpleProgressStore } from '../stores/useSimpleProgressStore'
import { Project, useProjectStore } from '../store/useProjectStore'
import { useProjectPolling } from '../hooks/useProjectPolling'
import { apiConfigManager } from '../utils/apiConfig'
import FailureHint from '../features/diagnostics/FailureHint'
import { nextLiveFailure } from '../features/diagnostics/failureHintPolicy'
import { shouldShowProjectListLoading } from './projectListLoading'

const { Content } = Layout
const { Title, Text } = Typography
const { Option } = Select

/** Stable identity for useProjectPolling restart binding (avoids resubscribe churn). */
function subscribeBackendRestart(onRestart: () => void) {
  return apiConfigManager.addListener(config => {
    if (config.isReady) onRestart()
  })
}

export default function HomePage() {
  useTranslation()
  const navigate = useNavigate()
  const { projects, setProjects, deleteProject, loading, setLoading } = useProjectStore()
  const [statusFilter, setStatusFilter] = useState<string>('all')
  // null until the model document has loaded; true blocks import until the first AI service is saved.
  const [setupNeeded, setSetupNeeded] = useState<boolean | null>(null)
  const [setupRequest, setSetupRequest] = useState(0)
  const [exampleBusy, setExampleBusy] = useState(false)
  const [aiSettings, setAiSettings] = useState<ModelSettings | null>(null)
  const importArea = useRef<HTMLDivElement>(null)
  const chooseAnotherVideo = () => {
    importArea.current?.scrollIntoView({ block: 'start' })
    importArea.current?.querySelector<HTMLElement>('textarea:not(:disabled), input[type="file"]:not(:disabled)')?.focus({ preventScroll: true })
  }
  const seenStatus = useRef<Record<string, string>>({})
  const [liveFailure, setLiveFailure] = useState<Project | null>(null)
  useEffect(() => {
    const step = nextLiveFailure(seenStatus.current, projects)
    seenStatus.current = step.previous
    if (step.failed) setLiveFailure(step.failed)
  }, [projects])

  // 프로젝트 폴링 Hook 사용
  const { refreshNow } = useProjectPolling({
    onProjectsUpdate: (updatedProjects) => {
      setProjects(updatedProjects || [])
      setLoading(false)
    },
    enabled: true,
    interval: 30000, // 30초마다 폴링, 잦은 요청 줄임
    // Mirror studio useWorkspace (#502): shell backend-started → refresh list now.
    // Module fn keeps the subscribe identity stable across HomePage re-renders.
    subscribeRestart: subscribeBackendRestart,
  })

  // 전역 안전장치: 실행 중인 프로젝트가 없으면 진행률 폴링을 강제로 멈추고 캐시를 비움
  useEffect(() => {
    const hasActive = projects.some(p => p.status === 'processing' || p.status === 'pending')
    if (!hasActive) {
      try {
        const { stopPolling, clearAllProgress } = useSimpleProgressStore.getState()
        stopPolling()
        clearAllProgress()
        console.log('실행 중인 프로젝트가 없어 전체 진행률 조회를 멈추고 캐시를 비움')
      } catch (e) {
        console.warn('전체 진행률 조회를 멈추는 중 문제 발생:', e)
      }
    }
  }, [projects])

  const loadProjects = async () => {
    // Returning from a project should refresh in the background, not turn the cached list into a spinner.
    setLoading(useProjectStore.getState().projects.length === 0)
    try {
      // 백엔드 API에서 실제 프로젝트 데이터 가져오기
      const projects = await projectApi.getProjects()
      // projects가 배열 타입인지 확인
      const safeProjects = Array.isArray(projects) ? projects : []
      setProjects(safeProjects)
    } catch (error) {
      acToast.error(t("프로젝트를 불러오지 못했습니다"))
      console.error('Load projects error:', error)
      // API 호출이 실패하면 빈 배열로 설정
      setProjects([])
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteProject = async (id: string) => {
    try {
      await projectApi.deleteProject(id)
      deleteProject(id)
      acToast.success(t("프로젝트를 삭제했습니다"))
    } catch (error) {
      const busy = (error as { response?: { status?: number } })?.response?.status === 409
      acToast.error(busy ? t("작업 중이라 삭제할 수 없습니다. 작업이 끝난 뒤 다시 시도해 주세요") : t("프로젝트를 삭제하지 못했습니다"))
      console.error('Delete project error:', error)
    }
  }

  // ProjectCard에서 「사용자가 직접 재시도를 누르고」 재시도 요청이 이미 성공한 뒤에 호출함.
  // ProjectCard.handleRetry가 이미 start/retryProcessing 요청을 보냈으므로, 여기서는
  // 안내 + 목록 새로고침만 담당하며, 재시도 요청을 다시 보내면 안 됨(카드 자체의 요청과 겹치고
  // loadProjects→재마운트→자동 시작 루프가 생김).
  useEffect(() => {
    let live = true
    modelSettingsApi.get().then(value => { if (live) setAiSettings(value) }).catch(() => { if (live) setAiSettings(null) })
    return () => { live = false }
  }, [])

  const replacement = recommendTimelineReplacement(aiSettings)

  const switchOptions = listSwitchModelOptions(aiSettings, {
    connectionId: aiSettings?.analysis?.connection_id,
    model: aiSettings?.analysis?.model,
  })

  /** X2: accept the dialog's connectionId/model; fall back to timeline replacement only when omitted. */
  const handleSwitchModelAndRetry = async (
    projectId: string,
    choice?: { connectionId: string; model: string },
  ) => {
    const nextModel = choice || recommendTimelineReplacement(aiSettings)
    const project = projects.find(item => item.id === projectId)
    if (!aiSettings || !nextModel || !project) {
      acToast.error(t("재시도에 실패했습니다. 나중에 다시 시도하세요."))
      return
    }
    const managed = !!(project.settings?.smart_import || project.processing_config?.smart_import)
      || ['highlight', 'promo'].includes(project.settings?.creative?.goal || project.processing_config?.creative?.goal)
    try {
      const saved = await modelSettingsApi.save(forSave(syncFollowingCover(aiSettings, {
        ...aiSettings,
        analysis: {
          connection_id: nextModel.connectionId,
          model: nextModel.model,
          capability: aiSettings.analysis?.capability || 'auto',
          model_source: 'user',
        },
      })), forSave(aiSettings))
      setAiSettings(saved)
      if (managed) await studioApi.retry(projectId, { scope: 'project', retry_kind: 'switch_model' })
      else await projectApi.retryProcessing(projectId)
      await handleRetryProject()
    } catch (error) {
      acToast.error(t("재시도에 실패했습니다. 나중에 다시 시도하세요."))
      console.error('Switch model and retry error:', error)
    }
  }

  const handleRetryProject = async () => {
    acToast.success(t("已开始重试处理项目"))
    try {
      await refreshNow()
    } catch (error) {
      console.error('Refresh after retry error:', error)
    }
  }

  const openExample = async () => {
    setExampleBusy(true)
    try {
      await startExampleProject(navigate)
      void loadProjects().catch(() => undefined)
    } catch (error) {
      acToast.error(t("예시 프로젝트를 지금은 사용할 수 없습니다"))
      console.error('Example project error:', error)
    } finally {
      setExampleBusy(false)
    }
  }

  const handleProjectCardClick = (project: Project) => {
    // 가져오는 중 상태의 프로젝트는 클릭해서 상세 페이지로 들어갈 수 없음
    if (project.status === 'pending' && !project.settings?.smart_import && !project.processing_config?.smart_import) {
      acToast.warning(t("가져오는 중입니다. 완료 후 상세 정보를 확인하세요."))
      return
    }
    
    // 그 외 상태는 정상적으로 상세 페이지로 진입 가능
    navigate(`/project/${project.id}`)
  }

  const pendingImports = projects.filter(needsImportConfirmation)
  const [resumingId, setResumingId] = useState<string>('')
  const filteredProjects = (projects || [])
    .filter(p => !needsImportConfirmation(p))
    .filter(project => {
      const matchesStatus = !statusFilter || statusFilter === 'all' || project.status === statusFilter || (statusFilter === 'error' && project.status === 'failed')
      return matchesStatus
    })
    .sort((a, b) => {
      // 생성 시간 역순으로 정렬, 최신이 맨 앞
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    })
  const interruptedProjects = filteredProjects.filter(
    p => (p.status === 'failed' || p.status === 'error') && p.error_code === 'service_restarted',
  )
  const showProjectListLoading = shouldShowProjectListLoading(loading, projects.length)
  const resumeInterrupted = async (project: Project) => {
    if (resumingId) return
    setResumingId(project.id)
    try {
      const managed = !!(project.settings?.smart_import || project.processing_config?.smart_import)
        || !!(project.settings?.studio_generation_status || project.processing_config?.studio_generation_status)
      if (managed) await studioApi.retry(project.id, { scope: 'project', retry_kind: 'same' })
      else await projectApi.retryProcessing(project.id)
      await handleRetryProject()
    } catch {
      acToast.error(t('재시도에 실패했습니다. 나중에 다시 시도하세요.'))
    } finally {
      setResumingId('')
    }
  }

  return (
    <Layout style={{
      minHeight: '100vh',
      background: 'var(--ac-bg)'
    }}>
      <Content className="ac-home-content" style={{ padding: '28px 56px 56px', position: 'relative' }}>
        <div style={{ maxWidth: '1200px', margin: '0 auto', position: 'relative' }}>
          {liveFailure && <FailureHint active project={liveFailure} />}
          <FirstRunSetup onStatus={setSetupNeeded} openRequest={setupRequest} />
          <div ref={importArea}><CreativeImport onImported={loadProjects} blocked={setupNeeded === true} onBlocked={() => setSetupRequest(n => n + 1)} onExample={() => void openExample()} exampleBusy={exampleBusy} /></div>
          {pendingImports.length>0&&<div className="studio-import-resume"><b>{t('미완료 가져오기')}</b>{pendingImports.map(p=><button key={p.id} className="studio-link" onClick={()=>navigate(`/import/${p.id}`)}>{p.name} · {t('가져오기 확인 계속')}</button>)}</div>}
          {interruptedProjects.length>0&&<div className="studio-import-resume" role="status" data-testid="interrupted-projects-resume"><b>{t('재시작으로 중단된 작업')}</b>{interruptedProjects.slice(0, 3).map(p=><button key={p.id} type="button" className="studio-link" disabled={!!resumingId} onClick={()=>void resumeInterrupted(p)}>{p.name} · {resumingId === p.id ? t('재개 중…') : t('계속 만들기')}</button>)}</div>}

          {!(setupNeeded && !projects.length) && <>
          {/* 프로젝트 관리 영역 */}
          <div style={{
            background: 'transparent',
            padding: '0',
            marginBottom: '32px'
          }}>
            {/* 프로젝트 목록 제목 영역 */}
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'baseline',
              marginTop: '32px',
              marginBottom: '20px'
            }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '12px' }}>
                <Title
                  level={2}
                  style={{ margin: 0, color: 'var(--ac-ink)', fontSize: '16px', fontWeight: 600 }}
                >{t("내 프로젝트")}</Title>
                <Text style={{ color: 'var(--ac-muted)', fontSize: '13px' }}>
                  {filteredProjects.length}
                </Text>
              </div>
              
              {/* 상태 필터를 오른쪽으로 이동 */}
              <div style={{ 
                display: 'flex', 
                alignItems: 'center'
              }}>
                <Select
                  className="ac-status-filter-select"
                  placeholder={t("모든 상태")}
                  value={statusFilter}
                  onChange={setStatusFilter}
                  variant="borderless"
                  style={{ minWidth: '120px', fontSize: '13px' }}
                  suffixIcon={
                    <span className="ac-status-filter-caret" aria-hidden="true">
                      <Icon.ChevronDown size={14} />
                    </span>
                  }
                  allowClear
                >
                  <Option value="all">{t("모든 상태")}</Option>
                  <Option value="completed">{t("已完成")}</Option>
                  <Option value="processing">{t("처리 중")}</Option>
                  <Option value="error">{t("처리 실패")}</Option>
                </Select>
              </div>
            </div>

            {/* 프로젝트 목록 내용 */}
             <div aria-busy={loading || undefined}>
               {showProjectListLoading ? (
                 <SkeletonGrid count={3} variant="project" ariaLabel={t("프로젝트 불러오는 중…")} />
               ) : filteredProjects.length === 0 ? (
                 projects.length === 0 ? (
                   /* 빈 상태는 DESIGN.md 기준: 한 문장 + 할 수 있는 한 가지. 예시 프로젝트는 Key가 필요 없으니, 먼저 결과를 보고 나서 내 영상을 가져오게 함. */
                   <div className="ac-empty">
                     <b>{t("아직 프로젝트가 없습니다")}</b>
                     <span>{t("위에서 영상을 가져오거나, 먼저 예시 프로젝트로 결과를 확인해 보세요.")}</span>
                     <div style={{ marginTop: 18 }}>
                       <Btn size="sm" loading={exampleBusy} onClick={() => void openExample()}>{t("예시 프로젝트 보기")}</Btn>
                     </div>
                   </div>
                 ) : (
                   <div className="ac-empty"><b>{t("일치하는 프로젝트가 없습니다")}</b></div>
                 )
               ) : (
                 <div className="ac-project-grid" style={{
                   display: 'grid',
                   gridTemplateColumns: 'repeat(auto-fill, minmax(290px, 1fr))',
                   gap: '18px',
                   alignItems: 'start',
                   justifyContent: 'start'
                 }}>
                   {filteredProjects.map((project: Project) => (
                     <div key={project.id} style={{ position: 'relative', zIndex: 1 }}>
                       <ProjectCard 
                         project={project} 
                         onDelete={handleDeleteProject}
                         onRetry={() => handleRetryProject()}
                         onClick={() => handleProjectCardClick(project)}
                         onChangeVideo={chooseAnotherVideo}
                         replacement={replacement}
                         switchOptions={switchOptions}
                         connectionCount={usableConnectionCount(aiSettings)}
                         analysisProvider={analysisProviderId(aiSettings)}
                         onSwitchAndRetry={handleSwitchModelAndRetry}
                       />
                     </div>
                   ))}
                 </div>
               )}
             </div>
           </div>
           </>}
        </div>
      </Content>
    </Layout>
  )
}



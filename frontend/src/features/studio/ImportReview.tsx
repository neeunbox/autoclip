import { useTranslation } from 'react-i18next'
import { t } from '../../i18n'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Btn } from '../../ui'
import { useWorkspace } from './useWorkspace'
import { studioApi, errorText } from './api'
import PlanSummary from './PlanSummary'
import { sourceFailure } from './importReadiness'
import { browserCookieRecovery, stageBrowserCookieRecovery } from './browserCookieRecovery'
import { analysisFailureText, downloadConnectionFailure } from './failureAction'
import { defaultImportOptions } from './types'
import './studio.css'

export default function ImportReview() {
  useTranslation()
  const { id } = useParams()
  const navigate = useNavigate()
  const { workspace, error, refresh } = useWorkspace(id)
  const [actionError,setActionError]=useState('')
  const [busy,setBusy]=useState(false)
  const retry=async()=>{if(!id)return;setBusy(true);setActionError('');try{await studioApi.correctPlan(id,{...defaultImportOptions,...workspace.plan?.overrides});refresh()}catch(e){setActionError(t(errorText(e)))}finally{setBusy(false)}}
  const running=workspace.analysis?.status==='running'
  const downloadConnection=downloadConnectionFailure(workspace.analysis)
  const producing=running&&workspace.analysis?.phase==='production'
  if(!id)return null
  return <main className="ac-page studio-import-review">
    <button className="ac-back" onClick={()=>navigate('/')}>{t("‹ 프로젝트")}</button>
    <h1 className="ac-title">{t("무엇을 만들지 확인")}</h1>
    <p className="studio-muted">{t("AI가 소재를 살펴본 뒤 제안합니다. 확인한 다음에야 실제 편집이 시작됩니다.")}</p>
    {running ? (
      <div className="studio-import-box ac-import-review-running" role="status" aria-busy="true">
        <h2>{producing ? t("제작이 시작되었습니다") : t("소스를 빠르게 분석하는 중")}</h2>
        <div className="ac-import-review-bar" aria-hidden="true" />
        <p className="studio-muted">{producing ? t("프로젝트에서 진행 상황을 확인하세요.") : t("적합한 콘텐츠 유형을 먼저 판단합니다. 확인해야 정식 편집이 시작됩니다.")}</p>
        {producing && <Btn variant="cta" onClick={() => navigate(`/project/${id}`)}>{t("제작 진행 상황 보기")}</Btn>}
      </div>
    ) : (
      <PlanSummary projectId={id} plan={workspace.plan} status={workspace.analysis?.status} onChanged={refresh} onStarted={() => navigate(`/project/${id}`)} />
    )}
    {(error||actionError||workspace.analysis?.status==='failed')&&<p role="alert" className="studio-error">{t(actionError||error||analysisFailureText(workspace.analysis?.error, workspace.analysis, workspace.generation))}</p>}
    {!running&&workspace.analysis?.status==='failed'&&browserCookieRecovery(workspace.analysis.error_code, workspace.analysis.error)&&<p className="studio-muted">{t("다음: 가져오기로 돌아가 로그인된 브라우저를 선택한 뒤 다시 생성하세요.")}</p>}
    {!running&&workspace.analysis?.status==='failed'&&browserCookieRecovery(workspace.analysis.error_code, workspace.analysis.error)?<div className="studio-actions"><Btn variant="cta" size="sm" onClick={()=>navigate(stageBrowserCookieRecovery())}>{t("로그인된 브라우저 선택")}</Btn><Btn size="sm" onClick={()=>navigate('/')}>{t("다른 동영상 사용")}</Btn></div>:!running&&workspace.analysis?.status==='failed'&&(sourceFailure(workspace.analysis.error_code)||downloadConnection)?<div className="studio-actions"><Btn size="sm" onClick={()=>navigate('/')}>{t("다른 동영상 사용")}</Btn></div>:!running&&(workspace.analysis?.status==='failed'||!workspace.plan)&&<div className="studio-actions"><Btn size="sm" loading={busy} onClick={retry}>{t("다시 식별")}</Btn><Btn size="sm" onClick={()=>navigate('/settings?section=ai')}>{t("模型设置")}</Btn></div>}
    {workspace.plan&&<details className="studio-details"><summary>{t("가져온 소스 보기")}</summary><video controls preload="metadata" className="studio-source-video" src={studioApi.source(id)}/></details>}
  </main>
}

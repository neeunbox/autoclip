import { useTranslation } from 'react-i18next'
import { t } from '../../i18n'
import { useEffect, useState } from 'react'
import { Btn, Row, Segmented, fmtDuration } from '../../ui'
import { AnalysisMode, Goal, ImportOptions, ImportPlan, defaultImportOptions, goalLabels, languages } from './types'
import PlanEditDialog from './PlanEditDialog'
import ImportPreferences from './ImportPreferences'
import { studioApi, errorText, errorCode } from './api'
import { useNavigate } from 'react-router-dom'
import { speechApi } from '../../services/api'
import TranscriptionGatePrompt from './TranscriptionGatePrompt'
import { isRecoveryCode, probeConfig } from './transcriptionRecovery'
import { useTranscriptionRecovery } from './useTranscriptionRecovery'

const contentLabels: Record<string,string> = {gameplay:'게임 녹화',talk:'설명 / 인터뷰',sport:'运动内容',vlog:'브이로그',mixed:'혼합 콘텐츠',other:'동영상 콘텐츠'}
const choices: {goal:Goal;description:string}[] = [
  {goal:'content',description:'음성과 의미를 바탕으로 완전한 클립 추출'},
  {goal:'highlight',description:'하이라이트를 찾고 핵심 과정을 보존'},
  {goal:'promo',description:'실제 장면으로 다양한 오프닝의 홍보 초안 제작'},
]
export default function PlanSummary({projectId, plan, status, onChanged, onStarted, remake}: {projectId:string;plan?:ImportPlan;status?:string;onChanged:()=>void;onStarted?:()=>void;remake?:boolean}) {
  useTranslation()
  const [analysisMode,setAnalysisMode]=useState<AnalysisMode>('subtitle')
  const [capability,setCapability]=useState<{visual_analysis:boolean;visual_model:string}|null>(null)
  useEffect(()=>{let live=true;studioApi.capabilities().then(v=>{if(live)setCapability(v)}).catch(()=>{if(live)setCapability(null)});return()=>{live=false}},[])
  const [open,setOpen]=useState(false)
  const [value,setValue]=useState<ImportOptions>({...defaultImportOptions})
  const [selected,setSelected]=useState<Goal[]>([])
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  // #418 rewrite: a coded gate 422 on confirm opens the same recovery controller as the import page (by code, never text).
  const [recovery,recover]=useTranscriptionRecovery({readiness:signal=>studioApi.readinessProbe(signal),getRuntimeStatus:signal=>speechApi.getRuntimeStatus(probeConfig(signal)),getModels:signal=>speechApi.getModels(probeConfig(signal)),installRuntime:signal=>speechApi.installRuntime({signal}),downloadModel:(model,signal)=>speechApi.downloadModel(model,{signal})},{onReady:()=>{recover.close();void start()}})
  const navigate=useNavigate()
  const running=status==='running'
  const awaiting=status==='awaiting_confirmation'
  useEffect(()=>{setAnalysisMode(plan?.recommended_analysis || 'subtitle');setSelected(plan?.suggested_goals || []);setValue({...defaultImportOptions,...plan?.overrides});setError('')},[plan?.id])
  const show=()=>{setError('');setOpen(true)}
  const start=async()=>{if(!plan||!selected.length)return;setBusy(true);setError('');recover.close();try{await studioApi.confirmPlan(projectId,plan.id,selected,value,analysisMode);if(onStarted)onStarted();else onChanged()}catch(e){const code=errorCode(e);if(isRecoveryCode(code))recover.open(code as string);else setError(t(errorText(e)))}finally{setBusy(false)}}
  const incompatible=analysisMode==='visual'&&selected.length===1&&selected[0]==='content'
  const unavailable=analysisMode==='visual'&&!capability?.visual_analysis
  const prefs=plan?.preferences
  const aspectLabel=(aspect:string)=>t(aspect==='portrait'?'9:16 세로':aspect==='landscape'?'16:9 가로':'保留原画幅')
  const aspectSummary=awaiting&&selected.length?selected.map(goal=>`${t(goalLabels[goal])} · ${aspectLabel(value.aspect || (goal==='promo'?'portrait':plan?.aspect || 'original'))}`).join(' / '):aspectLabel(prefs?.aspect || 'original')
  const controls = awaiting && plan && <>
    <Row label={t("분석 방식")} hint={analysisMode==='visual'
        ? <>{t("몇 장의 화면을 함께 분석해 동작과 장면을 더 잘 이해합니다. 모델 제공사 기준으로 과금됩니다.")}{capability?.visual_model?` · ${capability.visual_model}`:''}</>
        : unavailable ? t("현재 모델은 화면 분석을 지원하지 않습니다. 멀티모달 모델로 바꾸면 사용할 수 있습니다.") : t("자막 텍스트만 분석하는 가장 저렴한 방식입니다. 자막이 없으면 먼저 전사합니다.")}>
      <Segmented size="sm" ariaLabel={t("분석 방식")} value={analysisMode} onChange={value=>!busy&&setAnalysisMode(value)}
        options={[{value:'subtitle',label:t("자막만")},{value:'visual',label:t("자막 + 화면")}]} />
    </Row>
    <p className="studio-muted">{plan.suggested_goals.length?t("추천 유형이 선택되었습니다. 선택을 취소하거나 추가할 수 있습니다."):t("자동 추천을 제공하지 못했습니다. 소스에 맞는 유형을 선택하세요.")}{' '}{t("확인 후에만 상세 분석과 편집을 시작합니다.")}</p>
    <div className="studio-output-choices">{choices.map(({goal,description})=><label key={goal} className={`studio-output-choice ${selected.includes(goal)?'is-selected':''}`}><input type="checkbox" checked={selected.includes(goal)} disabled={busy} onChange={e=>setSelected(e.target.checked?[...selected,goal]:selected.filter(g=>g!==goal))}/><b>{t(goalLabels[goal])}</b>{plan.suggested_goals.includes(goal)&&<small>{t("建议")}</small>}<span className="studio-muted">{t(goal==='highlight'&&analysisMode==='subtitle'?'자막에서 하이라이트 문장을 찾아 앞뒤 핵심 과정을 남김':description)}</span></label>)}</div>
    {remake ? <ImportPreferences value={value} onChange={setValue} hideGoal/> :
      <details className="studio-details"><summary>{t("제작 설정 조정 (선택)")}</summary><ImportPreferences value={value} onChange={setValue} hideGoal/></details>}
  </>
  return <>
    <div className={`studio-plan-summary ${remake ? 'studio-remake-review' : ''} ${awaiting?'studio-plan-confirm':''}`}>
      {plan?.degrade_reason==='vision_unavailable_subtitle_fallback'&&<p role="status" className="studio-muted">{t('영상 분석 서비스를 일시적으로 사용할 수 없습니다. 자막 분석으로 전환하여 클립 제작을 계속합니다.')}</p>}
      {plan?.degrade_reason==='vision_invalid_subtitle_fallback'&&<p role="status" className="studio-muted">{t('화면 분석 결과를 사용할 수 없어 자막으로 전환해 계속합니다.')}</p>}
      {plan?.degrade_reason==='frame_extract_subtitle_fallback'&&<p role="status" className="studio-muted">{t('소스 화면을 읽지 못했습니다. 자막 분석으로 전환해 계속합니다.')}</p>}
      {plan?.degrade_reason==='source_too_long_subtitle_route'&&<p role="status" className="studio-muted">{t('화면 분석은 최대 120분 소스까지 지원합니다. 자막 분석으로 전환해 계속합니다.')}</p>}
      {remake && prefs ? <div className="studio-remake-heading">
        <h2 className="ac-h2">{t('새 제작 계획 확인')}</h2>
        <p className="studio-muted">{[
          selected.length ? aspectSummary : null,
          selected.some(goal => goal !== 'content') ? t('약 {{seconds}}초', {seconds: value.duration ?? prefs.duration}) : null,
          value.language === 'source' ? t('원래 언어') : languages.find(l => l.value === value.language)?.label,
          t(analysisMode === 'visual' ? '자막 + 화면' : '자막만'),
        ].filter(Boolean).join(' · ')}</p>
        {plan.mode === 'ai' && plan.reason && <p className="studio-muted">{t(plan.reason)}</p>}
      </div> : (
      <div>{prefs?<><b>{awaiting?t("이 소스로 만들 수 있는 콘텐츠"):plan?.mode==='ai'?t("AI 建议"):plan?.mode==='manual'?t("내 계획"):t("현재 계획")}</b><span className="studio-muted">{t(contentLabels[plan?.content_type || 'other'] ?? contentLabels.other)}{plan?.source_duration!=null?` · ${t('원본 {{duration}}', { duration: fmtDuration(plan.source_duration) })}`:''} · {prefs.goal==='content'?t("완전한 의미 단위로 선택"):t('영상당 기준 {{seconds}}초', { seconds: prefs.duration })} · {aspectSummary} · {prefs.language==='source' ? t('원래 언어') : languages.find(l=>l.value===prefs.language)?.label}</span><details><summary>{t("판단 근거 보기")}{plan?.mode==='ai' && plan.confidence<.6?t("· 신뢰도 낮음"):''}</summary><p className="studio-muted">{t(plan?.reason || '')}</p></details></>:<span className="studio-muted">{running?t("적합한 콘텐츠 유형을 빠르게 확인"):t("계획을 수정하고 다시 식별하세요")}</span>}</div>
      )}
      {awaiting && plan ? <>
        {remake ? <details className="studio-remake-controls" open={!plan.suggested_goals.length || undefined}>
          <summary>{t("계획 수정")}</summary>
          {controls}
        </details> : controls}
        {unavailable&&<p role="alert" className="studio-error">{t("현재 모델은 화면 분석을 지원하지 않습니다. 「자막만」을 선택하거나 설정에서 멀티모달 모델로 바꾸세요.")}</p>}
        {incompatible&&<p role="alert" className="studio-error">{t("「내용 클립」은 자막만 분석합니다. 화면 분석을 쓰려면 하이라이트나 홍보도 함께 선택하세요.")}</p>}
        {analysisMode==='subtitle'&&selected.includes('promo')&&<p className="studio-muted">{t("자막 홍보는 문구 생성을 위해 텍스트 모델을 한 번 추가 호출하며 제공업체 요금이 적용됩니다. 사용 전에 검토하세요.")}</p>}
        {remake && analysisMode === 'visual' && <p className="studio-muted">{t("몇 장의 화면을 함께 분석해 동작과 장면을 더 잘 이해합니다. 모델 제공사 기준으로 과금됩니다.")}</p>}
        <div className="studio-row studio-confirm-footer"><span className="studio-muted">{selected.length?t('제작할 콘텐츠 유형: {{count}}개', { count: selected.length }):t("콘텐츠 유형을 하나 이상 선택하세요")}</span><Btn variant="cta" disabled={!selected.length||busy||incompatible||unavailable} loading={busy} onClick={start}>{t("확인 후 제작 시작")}</Btn></div>
      </> : <div className="studio-actions">{plan?.selected_goals&&<span className="studio-muted">{plan.selected_goals.map(g=>t(goalLabels[g])).join(' / ')}</span>}<Btn size="sm" disabled={running} onClick={show}>{t("계획 수정")}</Btn></div>}
      {!open&&<TranscriptionGatePrompt state={recovery} busy={busy} onInstall={()=>recover.install()} onRetry={()=>recover.retry()} onContinue={()=>{recover.close();void start()}} navigate={navigate}/>}
      {!open&&error&&<p className="studio-error" role="alert">{error}</p>}
    </div>
    {open && <PlanEditDialog projectId={projectId} plan={plan} onClose={() => setOpen(false)}
      onSubmitted={() => { setOpen(false); onChanged() }} />}
  </>
}

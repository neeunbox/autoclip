import { useState, type ReactNode } from 'react'
import { Select } from 'antd'
import { useTranslation } from 'react-i18next'
import { t } from '../../i18n'
import type { Capability, ModelList, ModelSettings } from './modelSettingsApi'
import type { WhisperModel } from '../../services/api'
import {
  analysisImageMisconfig, analysisImageMisconfigCopy, applyAnalysisImageFix,
  applyCoverOff, applyFixedSelection, applyLocalTranscription, applySmartSelection, applyVisionFollow,
  collectModelGroups, isFixedSelected, isSmartSelected,
  preferredOffer, PURPOSE_SLOTS, slotSummary, visionWarning, WHISPER_MODELS,
  type PurposeId, type SlotLine,
} from './defaultModelSlots'
import { analysisUsesWeakLocalTimelineModel } from './weakLocalTimeline'
import WeakLocalTimelineNote from './WeakLocalTimelineNote'

function lineText(line: SlotLine): string {
  if (line.kind === 'off') return t('로컬 디자인 · 동영상 프레임')
  if (line.kind === 'empty') return t('모델 검색')
  if (line.kind === 'follow') return t('하이라이트 분석과 동일')
  if (line.kind === 'local') return t('{{model}} · 이 기기', { model: line.model })
  if (line.kind === 'smart') return t('{{model}} · 스마트 선택', { model: line.model })
  return line.provider
    ? t('{{model}} · {{provider}}', { model: line.model, provider: line.provider })
    : (line.model || '')
}

type Choice = {
  value: string
  label: string
  selected: boolean
  hint?: string
  disabled?: boolean
  apply: () => ModelSettings
}

type ChoiceGroup = { label: string; options: Choice[] }

function PurposeSelect({ settings, lists, purpose, title, onChange, showSmartChoices = false, whisperModels, sensevoiceInstalled }: {
  settings: ModelSettings; lists: Record<string, ModelList>; purpose: PurposeId; title: string
  onChange: (next: ModelSettings) => void; showSmartChoices?: boolean
  whisperModels?: WhisperModel[]; sensevoiceInstalled?: boolean
}) {
  const choices: Choice[] = []
  const cloudChoices: Choice[] = []
  const localChoices: Choice[] = []
  if (purpose === 'vision') choices.push({
    value: 'follow', label: t('하이라이트 분석과 동일'), selected: !settings.vision, apply: () => applyVisionFollow(settings),
  })
  if (purpose === 'cover') choices.push({
    value: 'off', label: t('로컬 디자인 · 동영상 프레임'), selected: slotSummary(settings, lists, 'cover').kind === 'off', apply: () => applyCoverOff(settings),
  })
  for (const { modelId, offers } of collectModelGroups(settings, lists, purpose)) {
    const targetList = purpose === 'transcription' ? cloudChoices : choices
    for (const offer of offers) {
      const label = t('{{model}} · {{provider}}', { model: modelId, provider: offer.displayName })
      const accountFailed = settings.connections.find(connection => connection.id === offer.connectionId)?.validation_status === 'failed'
      targetList.push({
        value: JSON.stringify(['user', offer.connectionId, modelId]), label,
        hint: accountFailed ? t('모델 연결 확인에 실패했습니다. ‘설정 → 서비스 제공자 및 모델’에서 키나 엔드포인트를 고친 뒤 생성하세요.') : offer.connected ? t('연결됨') : !offer.selectable ? t('모델 테스트에 실패했습니다. 다른 모델을 선택하거나 다시 테스트하세요.') : t('설정됨'),
        selected: isFixedSelected(settings, purpose, modelId, offer), disabled: !offer.selectable,
        apply: () => applyFixedSelection(settings, purpose, modelId, offer.connectionId),
      })
    }
    const preferred = preferredOffer(offers)
    if (preferred && (showSmartChoices || isSmartSelected(settings, purpose, modelId, preferred))) targetList.push({
      value: JSON.stringify(['preset', preferred.connectionId, modelId]),
      label: `${modelId} · ${preferred.displayName} · ${t('스마트 선택')}`,
      selected: isSmartSelected(settings, purpose, modelId, preferred),
      apply: () => applySmartSelection(settings, purpose, modelId, preferred.connectionId),
    })
  }
  if (purpose === 'transcription') {
    const dynamicLocal = whisperModels?.length
      ? whisperModels.map(m => ({
          name: m.name,
          hint: [m.size, m.recommended ? t('이 기기에 추천') : ''].filter(Boolean).join(' · ') || undefined,
        }))
      : WHISPER_MODELS.map(name => ({ name, hint: undefined }))
    for (const item of dynamicLocal) localChoices.push({
      value: item.name,
      label: `${t('이 기기의 Whisper')} · ${item.name}`,
      hint: item.hint,
      selected: settings.transcription?.provider === 'whisper_local' && settings.transcription.model === item.name,
      apply: () => applyLocalTranscription(settings, 'whisper_local', item.name),
    })
    const showSensevoice =
      sensevoiceInstalled === true
      || sensevoiceInstalled === undefined
      || settings.transcription?.provider === 'sensevoice_local'
    if (showSensevoice) {
      localChoices.push({
        value: 'sensevoice', label: t('이 기기의 SenseVoice'), selected: settings.transcription?.provider === 'sensevoice_local',
        apply: () => applyLocalTranscription(settings, 'sensevoice_local', 'SenseVoiceSmall'),
      })
    }
  }
  const allChoices = purpose === 'transcription' ? [...cloudChoices, ...localChoices] : choices
  const selectOptions: Array<Choice | ChoiceGroup> = purpose === 'transcription'
    ? [
        ...(cloudChoices.length ? [{ label: t('클라우드 전사 · 추천'), options: cloudChoices }] : []),
        ...(localChoices.length ? [{ label: t('로컬 전사 · 무료 오프라인'), options: localChoices }] : []),
      ]
    : choices
  const selected = allChoices.find(option => option.selected)
  const summary = slotSummary(settings, lists, purpose)
  // Keep an existing binding legible while discovering models or after its account list changes.
  const saved = summary.kind !== 'empty' ? { value: 'saved', label: lineText(summary) } : undefined
  if (purpose === 'analysis' && !allChoices.length && (!settings.saved || !saved)) {
    return <button type="button" className="ac-link-button" onClick={() => document.getElementById('ai-provider-search')?.focus()}>
      {t('먼저 서비스 연결')}
    </button>
  }
  return (
    <Select<string, Choice | ChoiceGroup> id={`ai-defaults-select-${purpose}`} aria-label={title} className="ac-purpose-select"
      showSearch optionFilterProp="label" listHeight={248} placeholder={t('모델 검색')}
      value={selected?.value ?? saved?.value} labelRender={({ label }) => label ?? saved?.label}
      // Chromium's native search clear can reopen the menu after Select handles Escape.
      onInputKeyDown={event => { if (event.key === 'Escape') event.preventDefault() }}
      options={selectOptions}
      optionRender={({ data }) => {
        const choice = data as Choice
        return <div className="ac-model-choice"><span>{choice.label}</span>{choice.hint && <small>{choice.hint}</small>}</div>
      }}
      notFoundContent={allChoices.length ? t('맞는 모델이 없습니다.') : t('아래 제공업체 설정에서 연결을 테스트하고 모델을 활성화하세요.')}
      onChange={value => {
        const option = allChoices.find(item => item.value === value)
        if (option && !option.disabled) onChange(option.apply())
      }}
    />
  )
}

export default function DefaultModels({ settings, lists, onChange, transcriptionNote = null, whisperModels, sensevoiceInstalled }: {
  settings: ModelSettings
  lists: Record<string, ModelList>
  onChange: (next: ModelSettings) => void
  transcriptionNote?: ReactNode
  whisperModels?: WhisperModel[]
  sensevoiceInstalled?: boolean
}) {
  useTranslation()
  const [showSmartChoices, setShowSmartChoices] = useState(false)
  const analysis = settings.analysis
  const analysisList = analysis && lists[analysis.connection_id]
  const analysisEntry = analysisList?.models.find(entry => entry.id === analysis?.model)
  const renderSlot = (slot: typeof PURPOSE_SLOTS[number]) => {
    const warning = slot.id === 'vision' ? visionWarning(settings, lists) : null
    return (
      <div key={slot.id} id={`ai-defaults-${slot.id}`} className="ac-purpose-slot">
        <div className="ac-purpose-card">
          <div className="ac-purpose-heading">
            <label className="ac-purpose-title" htmlFor={`ai-defaults-select-${slot.id}`}>{t(slot.titleKey)}</label>
            <span className="ac-purpose-kind">{t(slot.kindKey)}</span>
          </div>
          <PurposeSelect settings={settings} lists={lists} purpose={slot.id} title={t(slot.titleKey)} onChange={onChange} showSmartChoices={showSmartChoices} whisperModels={whisperModels} sensevoiceInstalled={sensevoiceInstalled} />
          {slot.id === 'analysis' && analysis && analysisEntry?.analysis && !analysisEntry.capability && !analysisList?.preview && (
            <label className="ac-note">
              {t('제공업체가 입력 유형을 명시하지 않았습니다. 모델 문서를 확인하고 선택하세요.')}
              <Select<Capability> aria-label={t('사용자 지정 모델 유형')} value={analysis.capability}
                options={[{ value: 'auto', label: t('자동 감지') }, { value: 'text', label: t('텍스트 전용') }, { value: 'multimodal', label: t('멀티모달') }]}
                onChange={capability => onChange({ ...settings, analysis: { ...analysis, capability } })} />
            </label>
          )}
          {slot.id === 'transcription' && <p className="ac-note">{t('플랫폼 자막이 있으면 자동 사용하며, 없을 때 이 설정으로 전사합니다.')}</p>}
          {slot.id === 'transcription' && settings.transcription_needs_repair && <p className="ac-note ac-note--error" role="alert">{t('기존 음성 인식 모델은 더 이상 지원되지 않습니다. 다른 모델을 선택하세요.')}</p>}
          {slot.id === 'cover' && !settings.cover?.model && !settings.prefer_local_cover && (
            <p className="ac-note">{t('설정을 먼저 저장하고 커버 모델은 나중에 선택할 수 있습니다.')}</p>
          )}
          {slot.id === 'cover' && <label className="ac-note" style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}><span>{t('표지 제작 방식')}</span>
            <select value={settings.cover_design_mode || 'crop_grade_text_only'} onChange={event => onChange({ ...settings,
              cover_design_mode: event.target.value as ModelSettings['cover_design_mode'] })}>
              <option value="crop_grade_text_only">{t('원본 사진 조판')}</option><option value="editorial_edit">{t('모델 편집')}</option>
            </select></label>}
          {slot.id === 'cover' && settings.cover_enabled && settings.cover?.model && (
            <label className="ac-note"><input type="checkbox" checked={settings.allow_send_frame}
              onChange={event => onChange({ ...settings, allow_send_frame: event.target.checked })} /> {t('커버 이미지 모델에 참고 프레임 업로드 허용')}</label>
          )}
          {slot.id === 'cover' && settings.cover_enabled && settings.cover?.model && (settings.cover_design_mode || 'crop_grade_text_only') !== 'editorial_edit' && (
            <p className="ac-note" role="status">{t('현재 「원본 프레임 편집」 모드여서 선택한 이미지 모델이 호출되지 않습니다. 「모델 편집」으로 전환하면 적용됩니다.')}</p>
          )}
          {slot.id === 'cover' && settings.cover_enabled && settings.cover?.model && settings.cover_design_mode === 'editorial_edit' && !settings.allow_send_frame && (
            <p className="ac-note" role="status">{t('커버 이미지 모델의 참고 프레임 업로드가 꺼져 있어 로컬 레이아웃만 사용됩니다(화면 이해에는 영향 없음).')}</p>
          )}
          {slot.id === 'cover' && !settings.cover_enabled && settings.cover?.model && (
            <button type="button" className="ac-link-button" onClick={() => onChange({ ...settings, cover_enabled: true, prefer_local_cover: false, cover_design_mode: 'editorial_edit' })}>
              {t('{{model}} 사용', { model: settings.cover.model })}
            </button>
          )}
        </div>
        {slot.id === 'transcription' && transcriptionNote}
        {warning && (
          <p className="ac-note ac-note--error" role="alert">
            {warning === 'follow'
              ? t('따라가는 모델에 시각 능력이 없습니다. 저장은 되지만 생성을 시작하기 전에 막힙니다.')
              : t('선택한 모델에 시각 능력이 없습니다. 저장은 되지만 생성을 시작하기 전에 막힙니다.')}
          </p>
        )}
        {slot.id === 'analysis' && analysisUsesWeakLocalTimelineModel(settings) && <WeakLocalTimelineNote />}
        {slot.id === 'analysis' && (() => {
          const fix = analysisImageMisconfig(settings)
          if (!fix) return null
          return (
            <div className="ac-note ac-note--error" role="alert" data-testid="analysis-image-misconfig">
              <p>{analysisImageMisconfigCopy(fix.model, fix.recommend)}</p>
              {fix.recommend && (
                <button
                  type="button"
                  className="ac-link-button"
                  data-testid="analysis-image-fix"
                  onClick={() => onChange(applyAnalysisImageFix(settings, fix))}
                >
                  {t('{{recommend}}(으)로 바꾸기', { recommend: fix.recommend })}
                </button>
              )}
            </div>
          )
        })()}
      </div>
    )
  }
  return (
    <div id="ai-defaults" className="ac-default-models">
      <div className="ac-default-models-head">
        <h3 className="ac-model-section-title">{t('기본 모델')}</h3>
        <button type="button" className="ac-link-button" onClick={() => document.getElementById('ai-provider-search')?.focus()}>
          {t('settings.providers.search')}
        </button>
      </div>
      {settings.connections.map(connection => {
        const list = lists[connection.id]
        return list?.source === 'cache' && list.warning
          ? <p key={connection.id} role="status" className="ac-note">{connection.name} · {t(list.warning)}</p>
          : null
      })}
      <div className="ac-purpose-grid">
        {PURPOSE_SLOTS.map(renderSlot)}
      </div>
      <label className="ac-note" style={{ marginTop: 8, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
        <input type="checkbox" checked={showSmartChoices} onChange={event => setShowSmartChoices(event.target.checked)} />
        {t('고급: 스마트 폴백 옵션 표시')}
      </label>
    </div>
  )
}

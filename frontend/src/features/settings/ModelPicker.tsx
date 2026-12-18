import { useState, type ReactNode } from 'react'
import { Select } from 'antd'
import { t } from '../../i18n'
import { Btn } from '../../ui'
import type { Capability, Connection, ModelEntry, ModelList, ModelSettings } from './modelSettingsApi'
import { analysisModels } from './modelDefaults'
import { endpointProviderReady } from './endpointProvider'
import { connectionReady, type Role } from './modelSettingsLogic'
import { isKnownWeakLocalTimelineModel } from './weakLocalTimeline'
import WeakLocalTimelineNote from './WeakLocalTimelineNote'
import LocalRecommendPull from './LocalRecommendPull'
import { belowLocalAnalysisGate, localAnalysisWarnCopy, localModelSizeLabel } from './localModelGate'
import { isImageMarker } from './modelKind'
import { cautionModelHint, certifiedBadgeText, isCertifiedModel, sortModelsCertifiedFirst } from './certifiedPresets'

export function eligibleModels(role: Role, models: ModelEntry[], mode: ModelSettings['analysis_mode']) {
  if (role === 'cover') return models.filter(m => m.image)
  if (role === 'transcription') return models.filter(m => m.asr)
  return analysisModels(models, role === 'vision' ? 'visual' : mode)
}

/**
 * Searchable model list for one role. Custom IDs are allowed where the service cannot enumerate them.
 * Refresh appears only when the list is not the live account list; a discovery error sits next to the field.
 */
export default function ModelPicker({ role, model, capability, connection, list, busy, listError, mode, actions, invalid, onChange, onCapability, onRefresh }: {
  role: Role
  model: string
  capability?: Capability
  connection?: Connection
  list?: ModelList
  busy: boolean
  listError?: string
  mode: ModelSettings['analysis_mode']
  actions?: ReactNode
  invalid?: boolean
  onChange: (model: string) => void
  onCapability?: (capability: Capability) => void
  onRefresh: () => void
}) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const endpointReady = !connection || endpointProviderReady(connection)
  const rawModels = list && endpointReady ? eligibleModels(role, list.models, mode) : []
  const models = (role === 'analysis' || role === 'vision')
    ? sortModelsCertifiedFirst(connection?.provider, rawModels)
    : rawModels
  const custom = search.trim()
  const allowCustom = endpointReady && (role !== 'transcription' || connection?.provider === 'compatible')
  const customIsImage = !!custom && isImageMarker(custom)
  const customBlocked = customIsImage && (role === 'analysis' || role === 'vision')
  const customOption = allowCustom && custom && !models.some(m => m.id === custom)
    ? [{
        value: custom,
        label: customBlocked
          ? t('이미지 생성 모델입니다. 표지만 가능합니다')
          : `${t('사용자 지정 모델 사용')}：${custom}`,
        disabled: customBlocked,
      }]
    : []
  const localProvider = connection?.provider === 'ollama' || connection?.provider === 'lmstudio'
  const tag = (m: ModelEntry) => {
    if (role === 'transcription') return m.asr_note ? ` · ${t(m.asr_note)}` : ''
    const bits: string[] = []
    if ((role === 'analysis' || role === 'vision') && m.capability) {
      bits.push(m.capability === 'multimodal' ? t('멀티모달') : t('텍스트 전용'))
    }
    if (localProvider && (role === 'analysis' || role === 'vision')) {
      const size = localModelSizeLabel(m, connection?.provider)
      if (size) bits.push(size)
    }
    return bits.length ? ` · ${bits.join(' · ')}` : ''
  }
  const optionLabel = (m: ModelEntry) => {
    const base = `${m.id}${tag(m)}`
    if ((role === 'analysis' || role === 'vision') && isCertifiedModel(connection?.provider, m.id)) {
      return `${base} · ${certifiedBadgeText()}`
    }
    if (role === 'analysis' && localProvider && belowLocalAnalysisGate(m)) {
      return `${base} ⚠`
    }
    return base
  }
  const selectedEntry = model ? models.find(m => m.id === model) || list?.models.find(m => m.id === model) : undefined
  const gateWarn = role === 'analysis' && localProvider && belowLocalAnalysisGate(selectedEntry || (model ? { id: model } : null))
  const cautionHint = (role === 'analysis' || role === 'vision') && !gateWarn
    ? cautionModelHint(connection?.provider, model)
    : null
  const unknownCapability = (role === 'analysis' || role === 'vision') && !!model && !!connection && !list?.models.find(m => m.id === model)?.capability
  const weakTimeline = role === 'analysis' && isKnownWeakLocalTimelineModel(connection?.provider, model, connection?.base_url)
  const stale = !!connection && connectionReady(connection) && !busy && (!!listError || !list || list.source !== 'live')
  // The generic preview warning is already covered by the row hint; account-specific warnings stay visible.
  const warning = list?.warning && list.warning !== '공개 카탈로그 미리보기입니다. API 키를 입력하면 계정에서 쓸 수 있는 모델을 확인합니다.' ? t(list.warning) : ''
  return <div style={{ width: '100%' }}>
    <Select aria-label={t(role === 'cover' ? '이미지 모델' : role === 'transcription' ? '받아쓰기 모델' : '모델')} disabled={!connection || !endpointReady} showSearch value={model || undefined} status={invalid ? 'error' : undefined} style={{ width: '100%' }}
      open={open} onDropdownVisibleChange={o => { setOpen(o); if (!o) setSearch('') }} onSearch={setSearch}
      placeholder={busy ? t('사용 가능한 모델을 가져오는 중…') : t(role === 'transcription' && connection?.provider !== 'compatible' ? '받아쓰기 모델 선택' : '모델을 선택하거나 검색하세요. 모델 이름을 직접 입력할 수도 있습니다')}
      loading={busy} optionFilterProp="value"
      notFoundContent={t(role === 'cover' ? '이 서비스에는 사용할 수 있는 이미지 모델이 없습니다.' : '사용할 수 있는 모델이 없습니다. API 키를 확인한 뒤 새로고침하세요.')}
      options={[...customOption, ...models.map(m => ({ value: m.id, label: optionLabel(m), disabled: role === 'transcription' && !m.asr_supported }))]}
      onChange={(value: string) => { if ((role === 'analysis' || role === 'vision') && isImageMarker(value)) return; onChange(value); setOpen(false) }} />
    {(actions || stale) && <div className="ac-model-control-action">
      {actions}
      {stale && <Btn variant="text" size="sm" onClick={onRefresh}>{t('刷新')}</Btn>}
    </div>}
    {(listError || warning) && <p className="ac-note ac-note--error">{listError || warning}</p>}
    {unknownCapability && onCapability && <Select aria-label={t('사용자 지정 모델 유형')} style={{ width: '100%', marginTop: 8 }} value={capability || 'auto'}
      options={[{ value: 'auto', label: t('자동 감지') }, { value: 'multimodal', label: t('멀티모달') }, { value: 'text', label: t('텍스트 전용') }]} onChange={onCapability} />}
    {gateWarn && (
      <p className="ac-note ac-note--error" role="status" data-testid="local-model-gate-warn" style={{ color: '#b91c1c' }}>
        {t(localAnalysisWarnCopy())}
      </p>
    )}
    {cautionHint && (
      <p className="ac-note" role="status" data-testid="certified-model-caution">
        {cautionHint}
      </p>
    )}
    {role === 'analysis' && connection?.provider === 'ollama' && (
      <LocalRecommendPull
        provider={connection.provider}
        baseUrl={connection.base_url}
        onPulled={(id) => { onChange(id); onRefresh() }}
      />
    )}
    {weakTimeline && <WeakLocalTimelineNote />}
    {role === 'transcription' && models.length > 0 && !models.some(m => m.asr_supported) && <p className="ac-note">{t('이 제공업체의 ASR은 아직 자막 타임스탬프에 맞춰져 있지 않습니다. 알리바바 클라우드, OpenAI 또는 로컬 Whisper를 선택하세요.')}</p>}
    {role === 'transcription' && (list?.preview || models.some(m => m.asr_preview)) && !model && !(warning || listError) && <small className="ac-note">{t('모델 카탈로그를 미리 볼 수 있습니다. 실제 사용 가능 여부는 계정 권한과 서비스 제공업체의 개통 상태에 따릅니다.')}</small>}
  </div>
}

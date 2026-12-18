import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { t } from '../../i18n'
import { Btn, Icon, Row, Section, SkeletonGrid, StatusDot } from '../../ui'
import api, { speechApi } from '../../services/api'
import { useModelSettings, type ModelSettingsStore } from './useModelSettings'
import { connectionReady, mainConnection, failedSelection, visionFollowLacksCapability, VISION_HINT_KEY, type SaveIssue } from './modelSettingsLogic'
import TrialRunPanel from './TrialRunPanel'
import type { Connection, ModelSettings, RoutingSummary } from './modelSettingsApi'
import ProviderFields from './ProviderFields'
import CustomRequestOptions from './CustomRequestOptions'
import ModelPicker from './ModelPicker'
import { isImageModel } from './modelKind'
import ProviderCatalog from './ProviderCatalog'
import ProviderDetail from './ProviderDetail'
import {
  catalogPreset, customConnectionId, sensevoiceAsrReady, whisperAsrReady,
  type CapabilityFilter, type LocalAsrReady,
} from './providerCatalogView'
import ModelSettingsLeaveGuard from './ModelSettingsLeaveGuard'
import DefaultModels from './DefaultModels'
import {
  analysisImageMisconfig, analysisImageMisconfigCopy, applyAnalysisImageFix,
  applyRequestedCloudTranscription, cloudTranscriptionDiscoverTargets, cloudTranscriptionSavePatch,
  cloudTranscriptionWaitExpired, CLOUD_TRANSCRIPTION_WAIT_MS,
} from './defaultModelSlots'
import { toConnection } from './customProvider'
import AddCustomProviderDialog from './AddCustomProviderDialog'
import { requestClipboardScan, takePendingSelect } from './keyGuideBus'
import { PROVIDERS } from './providers'
import { enabledUsageNotices } from './sponsorPromo'
import { useSponsorPromo } from './sponsorPromoWatch'
import type { UsageSlot } from './sponsorPromo'
import { useFlag } from '../../analytics/flags'

export function resolveConnectedProviderName(
  summary?: Pick<RoutingSummary, 'primary_provider' | 'primary_provider_name'> | null,
  primaryConn?: Pick<Connection, 'provider' | 'name'> | null,
): string {
  const pid = String(summary?.primary_provider || primaryConn?.provider || '').trim()
  const builtinEntry = pid && pid !== 'compatible' ? PROVIDERS[pid as keyof typeof PROVIDERS] : undefined
  if (builtinEntry?.short) return builtinEntry.short

  const rawSummaryName = String(summary?.primary_provider_name || '').trim()
  if (rawSummaryName) {
    const slugEntry = rawSummaryName.toLowerCase() !== 'compatible'
      ? PROVIDERS[rawSummaryName.toLowerCase() as keyof typeof PROVIDERS]
      : undefined
    if (slugEntry?.short) return slugEntry.short
    return rawSummaryName
  }

  if (primaryConn) {
    const connName = String(primaryConn.name || '').trim()
    if (connName) return connName
    return primaryConn.provider
  }
  return ''
}

export function useLocalAsrReady(settings: ModelSettings | null, active = true): LocalAsrReady {
  const [ready, setReady] = useState<LocalAsrReady>({})
  const hasSettings = Boolean(settings)
  const transcriptionProvider = settings?.transcription?.provider
  const transcriptionModel = settings?.transcription?.model
  useEffect(() => {
    if (!hasSettings || !active) return
    let alive = true
    const load = async () => {
      try {
        const [runtime, models] = await Promise.all([speechApi.getRuntimeStatus(), speechApi.getModels()])
        let sense: { status?: string } | null = null
        try { sense = await api.get('/sensevoice/status') } catch { sense = null }
        if (!alive) return
        const selected = transcriptionProvider === 'whisper_local' ? (transcriptionModel || 'base') : 'base'
        setReady({
          whisper: whisperAsrReady(runtime, models, selected),
          sensevoice: sensevoiceAsrReady(sense),
          whisperModels: Array.isArray(models) ? models : undefined,
        })
      } catch { /* keep last known readiness */ }
    }
    void load()
    const timer = window.setInterval(() => void load(), 15000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [active, hasSettings, transcriptionProvider, transcriptionModel])
  return ready
}

const ANCHORS: Record<string, string> = {
  model: 'ai-defaults', analysis: 'ai-defaults-analysis', vision: 'ai-defaults-vision',
  speech: 'ai-defaults-transcription', cover: 'ai-defaults-cover',
}
const issueAnchor = (issue: SaveIssue) => (
  `ai-defaults-${issue.role}`
)

function CustomGatewayRepair({ connection, m, onBack }: { connection: Connection; m: ModelSettingsStore; onBack: () => void }) {
  const { settings, lists, busy, listErrors } = m
  if (!settings) return null
  const main = mainConnection(settings)
  const isAnalysis = main?.id === connection.id
  const list = lists[connection.id]
  return (
    <div className="ac-provider-detail" data-provider-id="compatible" data-connect-kind="compatible">
      <button type="button" className="ac-back" onClick={onBack}>
        <Icon.Back />{t('settings.providers.back')}
      </button>
      <h3 className="ac-model-section-title">{connection.name || t('사용자 지정 OpenAI 호환 API')}</h3>
      <p className="ac-note">{t('settings.providers.repair_custom_hint')}</p>
      <ProviderFields
        connection={connection}
        placement="settings_model"
        keyHint={m.keyHints[connection.id]}
        onChoose={p => m.chooseProvider('analysis', p)}
        onEdit={patch => m.editConnection(connection, patch)}
      />
      <CustomRequestOptions value={connection} onEdit={patch => m.editConnection(connection, patch)} />
      <p className="ac-note">{t('이 제공업체가 지원하는 편집, 화면 분석, 음성 인식, 표지 모델을 설정합니다. 클라우드 음성 인식 시 오디오가 이 제공업체로 전송됩니다.')}</p>
      <Btn variant="cta" size="sm" onClick={() => void m.configureProvider(connection)}>{t('모델 자동 설정')}</Btn>
      {isAnalysis && settings.analysis
        ? <Row wide label={t('settings.providers.using_for_analysis')} hint={t('추천 모델이 선택되었습니다. 언제든 변경할 수 있습니다.')}>
            <ModelPicker
              role="analysis"
              model={settings.analysis.model || ''}
              capability={settings.analysis.capability}
              connection={connection}
              list={list}
              busy={!!busy[connection.id]}
              listError={listErrors[connection.id]}
              mode={settings.analysis_mode}
              invalid={isImageModel(settings.analysis.model)}
              onChange={value => m.update({ analysis: { connection_id: connection.id, model: value, capability: 'auto', model_source: 'user' } })}
              onCapability={capability => settings.analysis && m.update({ analysis: { ...settings.analysis, capability } })}
              onRefresh={() => void m.discover(connection, true)}
              actions={(
                <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                  <Btn variant="text" size="sm" disabled={!settings.analysis.model} loading={m.testing && m.testingKind === 'quick'} onClick={() => void m.test('analysis', 'quick')}>{t('빠른 테스트')}</Btn>
                  <Btn variant="text" size="sm" disabled={!settings.analysis.model} loading={m.testing && m.testingKind === 'trial'} onClick={() => void m.test('analysis', 'trial')}>{t('시범 실행')}</Btn>
                  {m.testing && m.testingKind === 'trial' && (
                    <Btn variant="text" size="sm" onClick={() => m.cancelTrial()}>{t('시범 실행 취소')}</Btn>
                  )}
                </span>
              )}
            />
            <p className="ac-note">{t('settings.providers.test_cost')}</p>
            {(() => {
              const fix = analysisImageMisconfig(settings)
              if (!fix) return null
              return (
                <div className="ac-note ac-note--error" role="alert" data-testid="analysis-image-misconfig">
                  <p>{analysisImageMisconfigCopy(fix.model, fix.recommend)}</p>
                  {fix.recommend && (
                    <Btn variant="text" size="sm" data-testid="analysis-image-fix" onClick={() => m.update(applyAnalysisImageFix(settings, fix))}>
                      {t('{{recommend}}(으)로 바꾸기', { recommend: fix.recommend })}
                    </Btn>
                  )}
                </div>
              )
            })()}
            {m.testWarning?.id === connection.id && (
              <p className="ac-note" role="status">{m.testWarning.text}</p>
            )}
            <TrialRunPanel result={m.lastTrialByConnection[connection.id]} trialStatus={connection.trial_status} />
          </Row>
        : <Row label={t('settings.providers.use_for_analysis')} hint={t('settings.providers.use_for_analysis_hint')}>
            <Btn size="sm" onClick={() => m.assignAnalysisConnection(connection)}>{t('settings.providers.use_for_analysis')}</Btn>
          </Row>}
    </div>
  )
}

export default function AIModelSettings({ requestedSection, requestedProvider = '', returnToImport = false, active = true }: { requestedSection: string; requestedProvider?: string; returnToImport?: boolean; active?: boolean }) {
  const translation = useTranslation() as { i18n?: { language?: string } }
  const promo = useSponsorPromo()
  const chatgptSubscriptionEnabled = useFlag('chatgpt_subscription_v1') === true
  const language = (translation?.i18n?.language || 'zh').toLowerCase().split('-')[0]
  const m = useModelSettings('settings_model', returnToImport && requestedProvider === 'cloud')
  const { settings } = m
  const asrReady = useLocalAsrReady(settings, active)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<CapabilityFilter>('all')
  const [moreOpen, setMoreOpen] = useState(false)
  const [switchMenuOpen, setSwitchMenuOpen] = useState(false)
  const switchMenuRef = useRef<HTMLDivElement | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(() => catalogPreset(requestedProvider)?.id || null)

  useEffect(() => {
    if (!switchMenuOpen) return
    const onPointer = (event: MouseEvent) => {
      if (switchMenuRef.current && !switchMenuRef.current.contains(event.target as Node)) setSwitchMenuOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setSwitchMenuOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [switchMenuOpen])
  const selected = catalogPreset(selectedId)
  const customSelected = settings?.connections.find(connection => connection.id === customConnectionId(selectedId))

  useEffect(() => {
    const preset = catalogPreset(requestedProvider)
    if (preset) setSelectedId(preset.id)
  }, [requestedProvider])
  useEffect(() => {
    const pending = takePendingSelect()
    if (pending) setSelectedId(pending)
  }, [settings])

  const cloudChoice = useRef(false)
  const cloudPending = useRef(false)
  const cloudDiscover = useRef(false)
  const cloudWaitStarted = useRef<number | null>(null)
  const [cloudTimedOut, setCloudTimedOut] = useState(false)
  const [cloudChecking, setCloudChecking] = useState(false)
  const [cloudNote, setCloudNote] = useState<{ provider: string; model: string } | null>(null)
  const lists = m.lists
  useEffect(() => {
    if (requestedProvider !== 'cloud' || !settings || cloudDiscover.current) return
    cloudDiscover.current = true
    for (const connection of cloudTranscriptionDiscoverTargets(settings)) {
      if (!lists[connection.id]) void m.discover(connection, false, 'manual')
    }
  }, [requestedProvider, settings, lists])
  useEffect(() => {
    if (!settings || cloudChoice.current) return
    const result = applyRequestedCloudTranscription(requestedProvider, settings, lists, { timedOut: cloudTimedOut })
    if (result.kind === 'idle') { setCloudChecking(false); return }
    if (result.kind === 'wait') {
      setCloudChecking(true)
      if (cloudWaitStarted.current == null) cloudWaitStarted.current = Date.now()
      const started = cloudWaitStarted.current
      if (cloudTranscriptionWaitExpired(started, Date.now())) { setCloudTimedOut(true); return }
      const timer = window.setTimeout(() => setCloudTimedOut(true), CLOUD_TRANSCRIPTION_WAIT_MS - (Date.now() - started))
      return () => window.clearTimeout(timer)
    }
    cloudChoice.current = true
    setCloudChecking(false)
    if (result.kind === 'selected') {
      const transcription = result.settings.transcription
      const note = { provider: result.providerLabel, model: result.model }
      m.update({ transcription })
      void m.save({ transcription }).then(saved => {
        if (saved.ok && !saved.validationFailed) setCloudNote(note)
      })
    } else {
      cloudPending.current = true
      setSelectedId('dashscope')
    }
  }, [requestedProvider, settings, lists, cloudTimedOut])

  const [customOpen, setCustomOpen] = useState(false)
  const revealAndScroll = (id: string, behavior?: ScrollBehavior) => {
    const el = document.getElementById(id)
    if (!el) return
    const disclosure = el.closest('details')
    if (disclosure && !disclosure.hasAttribute('open')) disclosure.setAttribute('open', '')
    el.scrollIntoView({ block: 'start', ...(behavior ? { behavior } : {}) })
  }
  useEffect(() => {
    const anchor = ANCHORS[requestedSection]
    if (!active || !settings || !anchor || selectedId) return
    const timer = window.setTimeout(() => revealAndScroll(anchor), 0)
    return () => window.clearTimeout(timer)
  }, [active, requestedSection, !!settings, selectedId])

  const openProvider = (id: string) => {
    m.setError('')
    setSelectedId(id)
    if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      window.scrollTo({ top: 0 })
    }
  }
  const closeProvider = () => setSelectedId(null)
  useEffect(() => {
    if (!selectedId) return
    m.setError('')
    if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      window.scrollTo({ top: 0 })
    }
  }, [selectedId])

  if (!settings) {
    return (
      <Section title={t('settings.providers.title')}>
        {m.error ? (
          <>
            <p className="ac-note">{m.error}</p>
            <Btn onClick={() => void m.load()}>{t('재시도')}</Btn>
          </>
        ) : (
          <SkeletonGrid count={4} variant="row" ariaLabel={t('불러오는 중…')} />
        )}
      </Section>
    )
  }
  const save = async () => {
    const patch = cloudTranscriptionSavePatch(cloudPending.current, settings, m.lists)
    if (returnToImport && requestedProvider === 'cloud' && !patch?.transcription && settings.transcription?.provider !== 'cloud') return false
    const result = await m.save(patch)
    if (result.ok && !result.validationFailed && patch?.transcription?.provider === 'cloud' && patch.transcription.model) {
      cloudPending.current = false
      const chosen = applyRequestedCloudTranscription('cloud', { ...settings, ...patch }, m.lists)
      if (chosen.kind === 'selected') setCloudNote({ provider: chosen.providerLabel, model: chosen.model })
    }
    if (result.issue) {
      revealAndScroll(issueAnchor(result.issue), 'smooth')
    }
    else if (result.validationFailed) revealAndScroll('ai-defaults', 'smooth')
    else if (returnToImport && result.ok && !result.returned) {
      m.setError(t('가져오기를 계속하려면 먼저 AI 서비스를 테스트해 활성화하거나 기본 분석 모델을 선택하세요.'))
      document.getElementById('ai-provider-search')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
    return result.ok
  }
  const needsCloudModel = returnToImport && requestedProvider === 'cloud' && settings.transcription?.provider !== 'cloud'
    && !cloudTranscriptionSavePatch(cloudPending.current, settings, m.lists)?.transcription
  const providerOf = (id?: string) => settings.connections.find(item => item.id === id)?.provider
  const usageSlots: UsageSlot[] = [
    { provider: providerOf(settings.analysis?.connection_id), label: 'analysis' },
    { provider: providerOf(settings.vision?.connection_id), label: 'vision' },
    { provider: settings.cover_enabled ? providerOf(settings.cover?.connection_id) : undefined, label: 'cover' },
    { provider: settings.transcription?.provider === 'cloud' ? providerOf(settings.transcription.connection_id) : undefined, label: 'transcription' },
  ]
  const usageNotices = enabledUsageNotices(usageSlots, promo, language)
  const hasConfiguredProvider = Boolean(settings.analysis?.model) || settings.connections.some(
    connection => Boolean(connection.has_key || connection.api_key?.trim() || connection.oauth_status?.connected || connection.provider === 'ollama' || connection.provider === 'lmstudio'),
  )
  const prioritizeCatalog = !hasConfiguredProvider
  const defaultModelsBlock = (
    <DefaultModels
      settings={settings}
      lists={m.lists}
      whisperModels={asrReady.whisperModels}
      sensevoiceInstalled={asrReady.sensevoice}
      onChange={next => m.update(next)}
      transcriptionNote={<>
        {cloudChecking && <p className="ac-note" role="status">{t('사용할 수 있는 클라우드 받아쓰기를 확인하는 중…')}</p>}
        {cloudNote && <p className="ac-note" role="status">{t('{{provider}}의 {{model}}로 바꿨습니다. 오디오는 클라우드에 업로드됩니다.', cloudNote)}</p>}
      </>}
    />
  )
  const primaryConn = mainConnection(settings)
  const readyConnections = settings.connections.filter(c => connectionReady(c))
  const focusProviderSearch = () => {
    setSwitchMenuOpen(false)
    const input = document.getElementById('ai-provider-search')
    input?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    input?.focus()
  }
  const providerCatalogBlock = (
    <ProviderCatalog
      settings={settings}
      query={query}
      filter={filter}
      moreOpen={moreOpen}
      selectedId={selectedId}
      primaryConnectionId={primaryConn?.id}
      asrReady={asrReady}
      unsavedConnectionIds={m.unsavedConnectionIds}
      chatgptSubscriptionEnabled={chatgptSubscriptionEnabled}
      onQuery={setQuery}
      onFilter={setFilter}
      onToggleMore={() => setMoreOpen(open => !open)}
      onOpen={openProvider}
      onSwitchPrimary={connection => void m.switchPrimaryProvider(connection)}
      onAdd={() => setCustomOpen(true)}
    />
  )
  const visionFailed = visionFollowLacksCapability(settings, m.lists)
  const invalid = failedSelection(settings)
  const failed = !!invalid || visionFailed
  const failureHint = invalid?.account ? t('모델 연결 확인에 실패했습니다. ‘설정 → 서비스 제공자 및 모델’에서 키나 엔드포인트를 고친 뒤 생성하세요.')
    : invalid ? t('{{model}} 검증에 실패했습니다. 다른 모델을 선택하거나 다시 테스트하세요.', { model: invalid.model }) : t(VISION_HINT_KEY)
  const summary = m.dirty ? undefined : settings.routing_summary
  const connectedProviderName = resolveConnectedProviderName(summary, primaryConn)
  const visionReady = summary
    ? summary.capabilities.vision.status === 'ready'
    : Boolean(!visionFailed && (settings.vision?.model || (settings.analysis?.model && settings.analysis.capability === 'multimodal')))
  const cloudAsrReady = summary
    ? summary.capabilities.transcription.status === 'cloud_ready'
    : settings.transcription?.provider === 'cloud'
  const aiCoverReady = summary
    ? summary.capabilities.cover.status === 'ai_ready'
    : Boolean(settings.cover_enabled && settings.cover?.model)
  const hasManualMultiProvider = Boolean(summary?.has_manual_overrides)
  const overviewCardBlock = (
    <section className="ac-overview-card ac-model-section" data-section="connected-overview">
      <div className="ac-overview-head">
        <span className="ac-overview-title">
          <span className="ac-overview-mark ac-overview-mark--ok" aria-hidden="true">✓</span>
          {t('settings.overview.connected_provider', { provider: connectedProviderName || t('사용자 지정 호환 API') })}
        </span>
        <div className="ac-provider-switcher" ref={switchMenuRef}>
          <button
            type="button"
            className="ac-link-button ac-provider-switcher-trigger"
            data-testid="overview-switch-provider-trigger"
            aria-haspopup="menu"
            aria-expanded={switchMenuOpen}
            onClick={() => setSwitchMenuOpen(open => !open)}
          >
            {t('settings.overview.switch_provider')}
            <span className="ac-provider-switcher-caret" aria-hidden="true">▾</span>
          </button>
          {switchMenuOpen && (
            <div className="ac-provider-switcher-menu" role="menu" data-testid="overview-switch-provider-menu">
              {readyConnections.map(conn => {
                const isCurrent = primaryConn?.id === conn.id
                const label = resolveConnectedProviderName(null, conn)
                return (
                  <button
                    key={conn.id}
                    type="button"
                    role="menuitemradio"
                    aria-checked={isCurrent}
                    className={`ac-provider-switcher-item${isCurrent ? ' is-current' : ''}`}
                    data-provider-switch-id={conn.id}
                    disabled={m.saving || m.testing}
                    onClick={() => {
                      setSwitchMenuOpen(false)
                      if (!isCurrent) void m.switchPrimaryProvider(conn)
                    }}
                  >
                    <span className="ac-provider-switcher-check" aria-hidden="true">{isCurrent ? '✓' : ''}</span>
                    <span className="ac-provider-switcher-name">{label}</span>
                    {isCurrent && <span className="ac-provider-switcher-tag">{t('settings.overview.current_provider_badge')}</span>}
                  </button>
                )
              })}
              {readyConnections.length > 0 && <div className="ac-provider-switcher-sep" role="separator" />}
              <button
                type="button"
                role="menuitem"
                className="ac-provider-switcher-item ac-provider-switcher-item--add"
                data-testid="overview-connect-new-provider"
                onClick={focusProviderSearch}
              >
                {t('settings.overview.connect_new_provider')}
              </button>
            </div>
          )}
        </div>
      </div>
      <ul className="ac-overview-rows">
        <li className="ac-overview-row">
          <span className="ac-overview-mark ac-overview-mark--ok" aria-hidden="true">✓</span>
          <span>{t('settings.overview.analysis_ready')}</span>
        </li>
        <li className={visionReady ? 'ac-overview-row' : 'ac-overview-row ac-overview-row--muted'}>
          <span className={visionReady ? 'ac-overview-mark ac-overview-mark--ok' : 'ac-overview-mark ac-overview-mark--muted'} aria-hidden="true">
            {visionReady ? '✓' : '○'}
          </span>
          <span>{visionReady ? t('settings.overview.vision_ready') : t('settings.overview.vision_subtitle_only')}</span>
        </li>
        <li className={cloudAsrReady ? 'ac-overview-row' : 'ac-overview-row ac-overview-row--muted'}>
          <span className={cloudAsrReady ? 'ac-overview-mark ac-overview-mark--ok' : 'ac-overview-mark ac-overview-mark--muted'} aria-hidden="true">
            {cloudAsrReady ? '✓' : '○'}
          </span>
          <span>{cloudAsrReady ? t('settings.overview.transcription_cloud') : t('settings.overview.transcription_local')}</span>
        </li>
        <li className="ac-overview-row">
          <span className="ac-overview-mark ac-overview-mark--ok" aria-hidden="true">✓</span>
          <span>{aiCoverReady ? t('settings.overview.cover_ai') : t('settings.overview.cover_local_frame')}</span>
        </li>
      </ul>
    </section>
  )
  const inLocalAsrDetail = Boolean(selected && (selected.id === 'whisper' || selected.id === 'sensevoice'))
  const inProviderDetail = Boolean(selected || customSelected)
  const noReadyAnalysisProvider = !inProviderDetail && !settings.analysis?.model && !settings.connections.some(c => connectionReady(c))
  const showSaveBar = (!inProviderDetail || inLocalAsrDetail) && !noReadyAnalysisProvider
  return <div className="ac-ai-settings" data-layout="v6">
    <ModelSettingsLeaveGuard dirty={m.dirtyRef} saving={m.saving} onSave={save} />
    {usageNotices.map(notice => {
      const usageKey = notice.label === 'vision' ? '화면 이해' : notice.label === 'cover' ? '커버' : notice.label === 'transcription' ? '음성 전사' : '분석'
      const who = PROVIDERS[notice.provider as keyof typeof PROVIDERS]?.short || notice.provider
      const body = notice.text || t(notice.status === 'out_of_service' ? '이 서비스가 중단되었습니다. 저장된 엔드포인트와 키는 그대로입니다.' : '이 서비스가 불안정합니다. 저장된 엔드포인트와 키는 그대로입니다.')
      return <p key={`${notice.provider}:${notice.label}`} className="ac-note" role="status" data-provider-service-notice={notice.status} data-usage-label={notice.label}>{t(usageKey)} · {who}：{body}</p>
    })}
    {settings.migration_warnings?.includes('cover_configuration_invalid') && <p role="alert" className="ac-note">{t('이전 표지 설정이 유효하지 않습니다. 표지 설정에서 서비스를 다시 선택하세요. 원래 설정 파일은 보존되었습니다.')}</p>}
    {settings.migration_warnings?.includes('purpose_reset_to_recommended') && <p role="alert" className="ac-note">{t('일부 용도는 그대로 이전할 수 없습니다. API 키는 유지했으며, 해당 모델은 추천 기본값으로 바꿨습니다. 이 안내는 한 번만 표시됩니다.')}</p>}
    {settings.migration_warnings?.includes('preset_catalog_updated') && <p role="alert" className="ac-note">{t('서비스 추천 목록이 업데이트되었습니다. 저장된 연결은 그대로이며, 새 연결부터 새 추천을 사용합니다.')}</p>}
    {settings.migration_warnings?.some(code => ['settings_configuration_invalid', 'analysis_configuration_invalid', 'vision_configuration_invalid', 'transcription_configuration_invalid'].includes(code)) && <p role="alert" className="ac-note">{t('일부 AI 설정을 읽을 수 없습니다. 서비스를 다시 선택하고 키를 입력하세요. 원래 설정은 보존되며, 수정 사항을 저장하면 손상된 파일이 백업됩니다.')}</p>}
    <fieldset className="ac-model-fields" disabled={m.saving || m.testing}>
      {customSelected ? (
        <div key={`custom-${customSelected.id}`} className="ac-shared-axis--detail">
          <CustomGatewayRepair connection={customSelected} m={m} onBack={closeProvider} />
        </div>
      ) : selected ? (
        <div key={`detail-${selected.id}`} className="ac-shared-axis--detail">
          <ProviderDetail key={selected.id} preset={selected} m={m} asrReady={asrReady} active={active} chatgptSubscriptionEnabled={chatgptSubscriptionEnabled} onBack={closeProvider} onSwitchProvider={setSelectedId} />
        </div>
      ) : (
        <div key="provider-grid" className="ac-shared-axis--grid">
        <header className="ac-settings-ai-head">
          <p className="ac-note">{t('settings.providers.subtitle')}</p>
          <Btn variant="text" size="sm" onClick={() => requestClipboardScan()}>{t('settings.key_guide.detect')}</Btn>
        </header>
        {prioritizeCatalog ? <>
          {providerCatalogBlock}
          <details className="ac-disclosure ac-model-section" data-section="default-models"><summary>{t('기본 모델')}</summary>
            {defaultModelsBlock}
          </details>
        </> : <>
          {overviewCardBlock}
          <details className="ac-disclosure ac-model-section" data-section="default-models" open={hasManualMultiProvider ? true : undefined}>
            <summary>{t('settings.overview.advanced_custom_models')}</summary>
            {defaultModelsBlock}
          </details>
          {providerCatalogBlock}
        </>}
        <details className="ac-disclosure ac-model-section"><summary>{t('고급')}</summary>
          <Row label={t('settings.providers.llm_max_concurrency')} hint={t('settings.providers.llm_max_concurrency_hint')}>
            <input
              aria-label={t('settings.providers.llm_max_concurrency')}
              className="ac-input"
              type="number"
              min={1}
              max={8}
              step={1}
              value={settings.llm_max_concurrency ?? 4}
              onChange={e => m.update({ llm_max_concurrency: Number(e.target.value) })}
            />
          </Row>
          <p className="ac-note">{t('settings.providers.llm_max_concurrency_safe')}</p>
          <p className="ac-note">
            {t('settings.providers.llm_max_concurrency_effective', {
              effective: settings.llm_max_concurrency_effective ?? settings.llm_max_concurrency ?? 4,
              limit: settings.llm_max_concurrency ?? 4,
            })}
          </p>
          {(!Number.isInteger(settings.llm_max_concurrency ?? 4)
            || (settings.llm_max_concurrency ?? 4) < 1
            || (settings.llm_max_concurrency ?? 4) > 8) && (
            <p className="ac-note" role="alert">{t('settings.providers.llm_max_concurrency_range')}</p>
          )}
          <Row label={t('텍스트 분할 크기')}><input aria-label={t('텍스트 분할 크기')} className="ac-input" type="number" min={1000} max={10000} step={500} value={settings.chunk_size} onChange={e => m.update({ chunk_size: Number(e.target.value) })} /></Row>
          <Row label={t('최소 점수')}><input aria-label={t('최소 점수')} className="ac-input" type="number" min={.1} max={1} step={.05} value={settings.min_score_threshold} onChange={e => m.update({ min_score_threshold: Number(e.target.value) })} /></Row>
          <Row label={t('모음당 최대 클립 수')}><input aria-label={t('모음당 최대 클립 수')} className="ac-input" type="number" min={1} max={20} value={settings.max_clips_per_collection} onChange={e => m.update({ max_clips_per_collection: Number(e.target.value) })} /></Row>
        </details>
        </div>
      )}
    </fieldset>
    {settings.model_substitutions?.map(item => {
      const role = item.purpose === 'vision' ? 'vision' : 'analysis'
      const binding = role === 'vision' ? settings.vision || settings.analysis : settings.analysis
      if (binding?.model_source !== 'preset' || binding.model !== item.saved_model || (item.connection_id && binding.connection_id !== item.connection_id)) return null
      return <p className="ac-note" role="status" key={role}>
        {t(role === 'vision' ? '시각 모델 {{saved}}을 사용할 수 없어 이번 작업에는 {{replacement}}을 사용했습니다.' : '분석 모델 {{saved}}을(를) 지금 사용할 수 없습니다. 이번에는 {{replacement}}을(를) 사용했습니다.', { saved: item.saved_model, replacement: item.replacement })}
        {' '}
        <Btn variant="text" size="sm" disabled={m.saving} onClick={() => void m.save({ [role]: { ...binding, model: item.replacement, model_source: 'user' } })}>{t('이 모델 저장')}</Btn>
      </p>
    })}
    {needsCloudModel && <p className="ac-note">{t('음성 인식을 지원하는 서비스를 연결하면 가져오기를 계속할 수 있습니다.')}</p>}
    {noReadyAnalysisProvider && !m.error && (
      <p className="ac-note" role="status" data-savebar-hint="no-analysis-provider">
        {t('settings.savebar.no_analysis_provider')}{' '}
        <button type="button" className="ac-link-button" onClick={() => document.getElementById('ai-provider-search')?.focus()}>
          {t('먼저 서비스 연결')}
        </button>
      </p>
    )}
    {!m.error && failed && <p role="alert" className="studio-error">{failureHint}</p>}
    {m.error && !selected && <p className="studio-error" role="alert">{m.error}</p>}
    {m.conflicted && <Btn size="sm" onClick={() => void m.load()}>{t('이 페이지의 변경 사항을 버리고 다시 불러오기')}</Btn>}
    {showSaveBar && (
      <div className="ac-savebar">
        <StatusDot tone={m.dirty ? 'muted' : failed ? 'error' : 'ok'} label={m.dirty ? t('저장하지 않은 변경 사항이 있습니다') : settings.saved ? t('설정을 저장했습니다') : t('처음 사용하는 설정입니다. 저장하면 적용됩니다')} />
        <Btn variant="cta" size="sm" className="ac-btn--pill" disabled={m.testing || needsCloudModel} loading={m.saving} onClick={() => void save()}>{returnToImport ? t('저장하고 가져오기 계속') : t('설정 저장')}</Btn>
      </div>
    )}
    <AddCustomProviderDialog open={customOpen} onClose={() => setCustomOpen(false)}
      onAuto={async draft => {
        const connection = toConnection(draft)
        const result = await m.configureProvider(connection, { ...settings, connections: [...settings.connections, connection] })
        if (result.ok) setCustomOpen(false)
        return result
      }}
      onSubmit={draft => { m.addCustomProvider(draft); setCustomOpen(false) }} />
  </div>
}

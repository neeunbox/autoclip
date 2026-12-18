import { trackExperience } from '../../analytics/experience'
import { trackSponsorLinkOpened } from '../../analytics/events'
import { hasTrackingParam } from '../../analytics/trackingUrl'
import { telemetryId } from '../../analytics/workflow'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ConfigProvider } from 'antd'
import { t } from '../../i18n'
import { Btn, Dialog, Icon, StatusDot } from '../../ui'
import { openExternalLink } from '../../utils/externalLinks'
import { useQuickConnect } from './useQuickConnect'
import { PROVIDERS } from './providers'
import ModelPicker from './ModelPicker'
import ProviderFields from './ProviderFields'
import { connectionReady, mainConnection, needsSetup } from './modelSettingsLogic'
import { setClipboardBannerSuppressed } from './keyGuideBus'
import { readSponsorPromo, subscribeSponsorPromo } from './sponsorPromoWatch'
import {
  NEUTRAL_PROVIDER_COPY,
  findDynamicProvider,
  localizedDynamicText,
  promotionAllowsUpsell,
  promotionBadge,
  promotionRecommends,
  promotionRegisterUrl,
  readPromoSnapshot,
  resolvePromoSlice,
  subscribePromoSnapshot,
} from './sponsorPromoState'
import {
  FIRST_RUN_CHOICES,
  FIRST_RUN_DEFAULT,
  firstRunOtherDefault,
  firstRunPrimaryAction,
  firstRunPrimaryLabel,
  firstRunSponsor,
} from './firstRunGuidance'


function optionTitle(id: string, language?: string): (() => string) | null {
  if (id === 'other') return () => t('다른 서비스')
  if (!firstRunSponsor(id)) return null
  if (PROVIDERS[id as keyof typeof PROVIDERS]) return () => PROVIDERS[id as keyof typeof PROVIDERS].short
  const dynamic = findDynamicProvider(id)
  if (!dynamic) return null
  return () => localizedDynamicText(dynamic.name, language) || dynamic.id
}

function choiceDetail(id: string, otherName: string, language?: string): string {
  if (id === 'other') return t('{{name}}부터 연결해 보세요', { name: otherName })
  const preset = PROVIDERS[id as keyof typeof PROVIDERS]
  if (preset) {
    if (preset.sponsor && promotionAllowsUpsell(id)) return preset.sponsor.description
    if (preset.sponsor) return t(NEUTRAL_PROVIDER_COPY)
    return preset.hint || ''
  }
  const dynamic = findDynamicProvider(id)
  if (!dynamic) return ''
  return promotionAllowsUpsell(id) ? (localizedDynamicText(dynamic.hint, language) || t(NEUTRAL_PROVIDER_COPY)) : t(NEUTRAL_PROVIDER_COPY)
}

/** Latest accepted choices. A locked selection stays even after it leaves the promotion. */
function choicesFor(latest: readonly string[], selected: string, locked: boolean): string[] {
  const shown = [...latest]
  if (locked && selected && !shown.includes(selected)) {
    const other = shown.indexOf('other')
    if (other === -1) shown.push(selected)
    else shown.splice(other, 0, selected)
  }
  return shown
}

/** The welcome screen opens this chooser when the user starts their own video. */
export default function FirstRunSetup({ onStatus, openRequest = 0 }: { onStatus?: (needed: boolean) => void; openRequest?: number }) {
  const navigate = useNavigate()
  const m = useQuickConnect('home_setup')
  const { settings } = m
  const [open, setOpen] = useState(false)
  const [choice, setChoice] = useState<string>(FIRST_RUN_DEFAULT)
  const choiceRef = useRef(choice)
  const [choices, setChoices] = useState<readonly string[]>(FIRST_RUN_CHOICES)
  const [notices, setNotices] = useState<Record<string, Record<string, string>>>({})
  const touched = useRef(false)
  const frozen = useRef(false)
  const stepRef = useRef<'choose' | 'connect'>('choose')
  const [step, setStep] = useState<'choose' | 'connect'>('choose')
  const initial = useRef<boolean | null>(null)
  if (settings && initial.current === null) initial.current = needsSetup(settings)
  const [connectingAttempt, setConnectingAttempt] = useState(false)
  const [ollamaConnecting, setOllamaConnecting] = useState(false)
  const needed = !!settings && !!initial.current && (!settings.saved || connectingAttempt)
  const saveConnection = async (manual = false) => {
    setConnectingAttempt(true)
    const result = manual ? await m.save() : await m.connect()
    if (result.ok && !result.validationFailed) setConnectingAttempt(false)
  }
  useEffect(() => { if (settings) onStatus?.(needed) }, [settings, needed])
  useEffect(() => {
    if (!needed) setOpen(false)
  }, [needed])
  useEffect(() => { if (openRequest > 0 && needed) setOpen(true) }, [openRequest])
  const presentation = useRef('')
  const showing = open && needed && !!settings
  useEffect(() => {
    if (!showing || step !== 'connect') return
    setClipboardBannerSuppressed(true)
    return () => setClipboardBannerSuppressed(false)
  }, [showing, step])
  const translation = useTranslation() as { i18n?: { language?: string } } | void
  const language = translation && translation.i18n ? translation.i18n.language : undefined
  const languageRef = useRef(language)
  languageRef.current = language
  const applyPromoRef = useRef<(() => void) | null>(null)
  useEffect(() => {
    if (!showing) {
      presentation.current = ''
      touched.current = false
      frozen.current = false
      stepRef.current = 'choose'
      setStep('choose')
      choiceRef.current = FIRST_RUN_DEFAULT
      setChoice(FIRST_RUN_DEFAULT)
      setChoices(FIRST_RUN_CHOICES)
      setNotices({})
      applyPromoRef.current = null
      return
    }
    if (!presentation.current) {
      presentation.current = telemetryId()
      trackExperience('setup_presented', { placement: 'home_setup', presentation_id: presentation.current, trigger: openRequest === 1 ? 'initial' : 'import_blocked' })
    }
    const apply = () => {
      const applied = readSponsorPromo()
      const snap = readPromoSnapshot()
      const resolved = resolvePromoSlice(snap, languageRef.current) || resolvePromoSlice(applied, languageRef.current)
      const nextChoices = resolved?.firstRunChoices || resolved?.choices
      if (!nextChoices) return
      setNotices(snap?.notices || applied?.notices || {})
      const locked = touched.current || frozen.current || stepRef.current !== 'choose'
      setChoices(choicesFor(nextChoices, choiceRef.current, locked))
      if (locked) return
      const nextDefault = resolved?.firstRunDefault || resolved?.defaultChoice || FIRST_RUN_DEFAULT
      choiceRef.current = nextDefault
      setChoice(nextDefault)
    }
    applyPromoRef.current = apply
    apply()
    const stopPromo = subscribeSponsorPromo(apply)
    const stopSnap = subscribePromoSnapshot(apply)
    return () => { applyPromoRef.current = null; stopPromo(); stopSnap() }
  }, [showing, openRequest])
  useEffect(() => {
    if (showing) applyPromoRef.current?.()
  }, [showing, language])
  const otherDefault = firstRunOtherDefault(language)
  const noticeLanguage = (language || 'zh').toLowerCase().split('-')[0]
  const otherName = PROVIDERS[otherDefault].short
  const action = (value: 'later' | 'open_settings' | 'one_click' | 'connect_recommended', provider?: string) =>
    trackExperience('setup_action', { placement: 'home_setup', presentation_id: presentation.current, action: value, ...(provider ? { provider } : {}) })
  if (!settings || !needed) return null

  // Only the overlay closes. The import zone stays on the setup card until analysis is actually saved.
  const later = () => { if (m.saving || ollamaConnecting) return; setConnectingAttempt(false); action('later'); setOpen(false) }
  const goSettings = () => {
    action('open_settings')
    setOpen(false)
    navigate('/settings?section=ai&return_import=1', { state: { settingsEntry: 'home_setup' } })
  }
  const goChatGPTSubscription = () => {
    action('open_settings', 'chatgpt_subscription')
    setOpen(false)
    navigate('/settings?section=ai&return_import=1&provider=chatgpt_subscription', { state: { settingsEntry: 'home_setup' } })
  }
  const ollamaReady = Boolean(m.localOllama?.available && m.localOllama.recommended_model)
  const showZeroKey = Boolean(m.chatgptSubscriptionAvailable) || ollamaReady
  const quickConnectOllama = async () => {
    if (!m.localOllama?.recommended_model || !m.connectLocalOllama) return
    setOllamaConnecting(true)
    try {
      const result = await m.connectLocalOllama(m.localOllama.recommended_model, m.localOllama.base_url)
      if (result.ok) {
        action('connect_recommended', 'ollama')
        setOpen(false)
      }
    } finally {
      setOllamaConnecting(false)
    }
  }
  const primary = () => {
    frozen.current = true
    touched.current = true
    const next = firstRunPrimaryAction(choice)
    if (next === 'open_settings') { goSettings(); return }
    if (next === 'connect_recommended') {
      action('connect_recommended', otherDefault)
      m.chooseProvider('analysis', otherDefault)
      stepRef.current = 'connect'
      setStep('connect')
      return
    }
    const sponsor = firstRunSponsor(choice)
    const builtin = sponsor ? PROVIDERS[sponsor as keyof typeof PROVIDERS] : undefined
    const dynamic = sponsor && !builtin ? findDynamicProvider(sponsor) : undefined
    if (!sponsor || (!builtin && !dynamic)) return
    action('one_click', sponsor)
    const snap = readPromoSnapshot()
    const packaged = !snap || snap.source === 'bundled' ? (builtin?.sponsor?.registerUrl || dynamic?.registerUrl || '') : ''
    const href = promotionRegisterUrl(sponsor, packaged)
    if (href) {
      trackSponsorLinkOpened({ sponsor, target: 'register', placement: 'home_setup', has_tracking_param: hasTrackingParam(href) })
      openExternalLink(href)
    }
    if (builtin) m.chooseProvider('analysis', sponsor as keyof typeof PROVIDERS)
    else m.selectProvider(sponsor)
    stepRef.current = 'connect'
    setStep('connect')
  }
  const main = mainConnection(settings)
  const model = settings.analysis?.model
  const status = !main || !connectionReady(main) ? t('서비스의 API 키를 붙여 넣으세요.')
    : t('이 제공업체가 지원하는 편집, 화면 분석, 음성 인식, 표지 모델을 설정합니다. 클라우드 음성 인식 시 오디오가 이 제공업체로 전송됩니다.')
  const sponsorId = firstRunSponsor(choice)
  const builtinSelected = sponsorId ? PROVIDERS[sponsorId as keyof typeof PROVIDERS] : undefined
  const dynamicSelected = sponsorId && !builtinSelected ? findDynamicProvider(sponsorId) : undefined
  const snapNow = readPromoSnapshot()
  const packagedNow = !snapNow || snapNow.source === 'bundled' ? (builtinSelected?.sponsor?.registerUrl || dynamicSelected?.registerUrl || '') : ''
  const liveLink = sponsorId ? promotionRegisterUrl(sponsorId, packagedNow) : null
  const sponsorName = choice === 'other'
    ? otherName
    : builtinSelected
      ? builtinSelected.short
      : dynamicSelected
        ? localizedDynamicText(dynamicSelected.name, language) || dynamicSelected.id
        : ''
  const label = choice !== 'other' && sponsorId && !liveLink
    ? { key: '다음' }
    : firstRunPrimaryLabel(choice, sponsorName)
  const connecting = step === 'connect' && !!main

  const dialogTitle = connecting && sponsorName
    ? t('{{name}} 연결', { name: sponsorName })
    : t('选择 AI 服务商')

  return <Dialog open={open} onClose={later} title={dialogTitle}
    description={connecting ? (choice === 'other' || !liveLink ? t('아래에 API 키를 붙여 넣으세요.') : t('브라우저에서 가입을 마친 뒤 아래에 API 키를 붙여 넣으세요.')) : undefined}
    footer={<div className="ac-setup-foot">
      {connecting
        ? <Btn variant="text" size="sm" disabled={m.saving} onClick={() => setStep('choose')}>{t('뒤로')}</Btn>
        : <Btn variant="text" size="sm" onClick={later}>{t('나중에 설정')}</Btn>}
      {connecting
        ? <Btn variant="cta" size="sm" loading={m.saving} disabled={!main || !connectionReady(main)} onClick={() => void saveConnection()}>{t('모델 자동 설정')}</Btn>
        : <Btn variant="cta" size="sm" onClick={primary}>{t(label.key, label.values)}</Btn>}
    </div>}>
    <ConfigProvider theme={{ token: { zIndexPopupBase: 1300 } }}>
      <div className="ac-setup-dialog ac-ai-settings">
        {connecting && main ? <>
          <fieldset className="ac-model-fields" disabled={m.saving}>
            <ProviderFields connection={main} hideProvider placement="home_setup"
              keyHint={m.keyHints[main.id]}
              onChoose={p => m.chooseProvider('analysis', p)} onEdit={patch => m.editConnection(main, patch)} />
          </fieldset>
          <div className="ac-setup-status"><StatusDot tone="muted" label={status} /></div>
          {connectionReady(main) && <details className="studio-details"><summary>{t('모델 직접 선택')}</summary><ModelPicker role="analysis" connection={main} model={model || ''}
            mode={settings.analysis_mode} list={m.lists[main.id]} busy={!!m.busy[main.id]} listError={m.listErrors[main.id]}
            onRefresh={() => void m.discover(main, true)}
            onChange={value => m.update({ analysis: { connection_id: main.id, model: value, capability: 'auto', model_source: 'user' } })} />
            <Btn size="sm" disabled={m.saving || !model?.trim()} onClick={() => void saveConnection(true)}>{t('연결 후 저장')}</Btn>
          </details>}
          {m.error && <p className="studio-error" role="alert">{m.error}</p>}
          {m.suggestedModelFix?.connectionId === main.id && (
            <div style={{ marginTop: 8 }}>
              <Btn size="sm" variant="cta" disabled={m.saving} onClick={async () => {
                setConnectingAttempt(true)
                const result = await m.applySuggestedModelFix?.()
                if (result?.ok && !result.validationFailed) setConnectingAttempt(false)
              }}>
                {t('{{model}}(으)로 전환 후 다시 테스트', { model: m.suggestedModelFix.recommendedModel })}
              </Btn>
            </div>
          )}
        </> : <>
          <div className="ac-choice-list" role="radiogroup" aria-label={t('选择 AI 服务商')}>
            {choices.map(id => {
              const title = optionTitle(id, language)
              if (!title) return null
              const preset = id === 'other' ? undefined : PROVIDERS[id as keyof typeof PROVIDERS]
              const dynamic = id === 'other' || preset ? undefined : findDynamicProvider(id)
              const offerText = preset?.sponsor?.offer || (dynamic ? localizedDynamicText(dynamic.offer, language) : '')
              const promoted = id !== 'other' && promotionAllowsUpsell(id)
              const customBadge = id === 'other' ? undefined : promotionBadge(id, language)
              const detail = choiceDetail(id, otherName, language)
              return <button key={id} type="button" role="radio" className="ac-choice" aria-checked={choice === id}
                onClick={() => { touched.current = true; choiceRef.current = id; setChoice(id) }}>
                <span className="ac-choice-text">
                  <b>
                    {title()}
                    {customBadge !== undefined
                      ? (
                        <>
                          {customBadge ? <span className="ac-badge">{customBadge}</span> : null}
                          {promoted && !dynamic && <span className="ac-badge" data-promo="sponsor">{t('settings.providers.badge.sponsor')}</span>}
                        </>
                      )
                      : (
                        <>
                          {promotionRecommends(id) && <span className="ac-badge">{t('推荐')}</span>}
                          {promoted && !dynamic && promotionRecommends(id) && (
                            <span className="ac-badge" data-promo="sponsor">{t('settings.providers.badge.sponsor')}</span>
                          )}
                          {promoted && !promotionRecommends(id) && offerText && (
                            <span className="ac-badge" data-promo="sponsor">
                              {dynamic ? offerText : `${t('赞助')} · ${offerText}`}
                            </span>
                          )}
                        </>
                      )}
                  </b>
                  <span title={detail}>{detail}</span>
                </span>
                {choice === id && <Icon.Check />}
              </button>
            })}
          </div>
          {notices[choice] && <p className="ac-note">{notices[choice][noticeLanguage] || notices[choice].en || notices[choice].zh}</p>}
          {showZeroKey && <div className="ac-import-zero-key">
            <span className="studio-muted">{t('API 키 없이 빠르게 시작')}</span>
            <div className="studio-actions">
              {ollamaReady && m.localOllama?.recommended_model && (
                <Btn size="sm" loading={ollamaConnecting} disabled={m.saving || ollamaConnecting} onClick={() => void quickConnectOllama()}>
                  {t('로컬 Ollama 바로 연결 ({{model}})', { model: m.localOllama.recommended_model })}
                </Btn>
              )}
              {m.chatgptSubscriptionAvailable && (
                <Btn size="sm" disabled={m.saving || ollamaConnecting} onClick={goChatGPTSubscription}>
                  {t('ChatGPT 구독으로 로그인 (키 불필요)')}
                </Btn>
              )}
            </div>
          </div>}
          {m.error && <p className="studio-error" role="alert">{m.error}</p>}
          <p className="ac-note">{t('나중에 설정에서 바꿀 수 있습니다')}</p>
          <p className="ac-note"><button type="button" className="ac-link-button" disabled={m.saving || ollamaConnecting} onClick={goSettings}>{t('설정에서 다른 서비스 선택')}</button></p>
        </>}
      </div>
    </ConfigProvider>
  </Dialog>
}

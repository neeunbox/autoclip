import { trackExperience } from '../../analytics/experience'
import { trackSponsorLinkOpened } from '../../analytics/events'
import { hasTrackingParam } from '../../analytics/trackingUrl'
import { telemetryProvider } from '../../analytics/successRateContract'
import { telemetryId } from '../../analytics/workflow'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { t } from '../../i18n'
import { Btn, Icon } from '../../ui'
import { openExternalLink } from '../../utils/externalLinks'
import { useQuickConnect } from '../settings/useQuickConnect'
import { PROVIDERS, recommendedSetupProviders, type ProviderKey } from '../settings/providers'
import {
  NEUTRAL_PROVIDER_COPY,
  findDynamicProvider,
  isTrustedSponsorId,
  localizedDynamicText,
  promotionAllowsUpsell,
  promotionRecommends,
  promotionRegisterUrl,
  promotionSetupChoice,
} from '../settings/sponsorPromoState'
import { useSponsorPromo } from '../settings/sponsorPromoWatch'

const STEPS = ['provider', 'key', 'connect'] as const
type Step = (typeof STEPS)[number]

const STEP_LABEL: Record<Step, () => string> = {
  provider: () => t('서비스 선택'),
  key: () => t('키 입력'),
  connect: () => t('연결 후 저장'),
}

function selectableProvider(id: string | null): string | null {
  if (!id) return null
  if (id in PROVIDERS) return id as ProviderKey
  return findDynamicProvider(id)?.id || null
}

function setupRowMeta(id: string, language?: string) {
  const builtin = PROVIDERS[id as ProviderKey]
  if (builtin) {
    return {
      short: builtin.short,
      placeholder: builtin.placeholder,
      registerUrl: builtin.sponsor?.registerUrl || '',
      offer: builtin.sponsor?.offer || '',
      description: builtin.sponsor && promotionAllowsUpsell(id) ? builtin.sponsor.description : builtin.sponsor ? t(NEUTRAL_PROVIDER_COPY) : builtin.hint,
      hasSponsor: Boolean(builtin.sponsor),
    }
  }
  const dynamic = findDynamicProvider(id)
  if (!dynamic) return undefined
  return {
    short: localizedDynamicText(dynamic.name, language) || dynamic.id,
    placeholder: dynamic.placeholder || 'sk-…',
    registerUrl: dynamic.registerUrl,
    offer: localizedDynamicText(dynamic.offer, language),
    description: promotionAllowsUpsell(id) ? (localizedDynamicText(dynamic.hint, language) || t(NEUTRAL_PROVIDER_COPY)) : t(NEUTRAL_PROVIDER_COPY),
    hasSponsor: true,
  }
}

/**
 * Replaces the import zone until an analysis model is saved.
 * Dismissing the first-run overlay does not unmount this card.
 */
export default function ImportSetupCard({ onExample, exampleBusy = false, keptMaterial = false }: {
  onExample?: () => void
  exampleBusy?: boolean
  keptMaterial?: boolean
}) {
  const translation = useTranslation() as { i18n?: { language?: string } } | void
  const language = translation && translation.i18n ? translation.i18n.language : undefined
  const promo = useSponsorPromo()
  const navigate = useNavigate()
  const connect = useQuickConnect('import_card')
  const [step, setStep] = useState<Step>('provider')
  const [provider, setProvider] = useState<string | null>(() => selectableProvider(promotionSetupChoice(recommendedSetupProviders())))
  const recommended = recommendedSetupProviders()
  const providers = provider && !recommended.includes(provider) ? [...recommended, provider] : recommended
  const touched = useRef(false)
  const lockedProvider = useRef<string | null>(null)
  useEffect(() => {
    if (lockedProvider.current || touched.current || step !== 'provider') return
    setProvider(selectableProvider(promotionSetupChoice(recommendedSetupProviders())))
  }, [promo, step, language])
  const [apiKey, setApiKey] = useState('')
  const presentation = useRef('')
  useEffect(() => {
    if (presentation.current) return
    presentation.current = telemetryId()
    trackExperience('setup_presented', {
      placement: 'import_card',
      presentation_id: presentation.current,
      trigger: 'initial',
    })
  }, [])
  const done = (name: Step) => {
    trackExperience('setup_step_done', {
      placement: 'import_card',
      step: name,
      presentation_id: presentation.current,
      provider: telemetryProvider(provider),
    })
  }
  const identity = lockedProvider.current || provider
  const preset = identity ? setupRowMeta(identity, language) : undefined
  const index = STEPS.indexOf(step)
  const canContinue = !!provider && providers.includes(provider)
  const next = () => {
    if (step === 'provider') {
      if (!canContinue || !provider) return
      lockedProvider.current = provider
      touched.current = true
      connect.selectProvider(provider)
      done('provider')
      setStep('key')
      return
    }
    if (step === 'key') {
      const key = apiKey.trim()
      if (!key) return
      connect.setKey(key)
      done('key')
      setStep('connect')
    }
  }
  const back = () => {
    if (step === 'key') {
      lockedProvider.current = null
      setApiKey('')
    }
    setStep(STEPS[index - 1])
  }
  const save = async () => {
    const result = await connect.connect()
    if (result.ok && !result.validationFailed) done('connect')
  }
  const [ollamaConnecting, setOllamaConnecting] = useState(false)
  const ollamaReady = Boolean(connect.localOllama?.available && connect.localOllama.recommended_model)
  const showZeroKey = step === 'provider' && (Boolean(connect.chatgptSubscriptionAvailable) || ollamaReady)
  const quickConnectOllama = async () => {
    if (!connect.localOllama?.recommended_model || !connect.connectLocalOllama) return
    setOllamaConnecting(true)
    try {
      const result = await connect.connectLocalOllama(connect.localOllama.recommended_model, connect.localOllama.base_url)
      if (result.ok) {
        trackExperience('setup_step_done', {
          placement: 'import_card',
          step: 'connect',
          presentation_id: presentation.current,
          provider: telemetryProvider('ollama'),
        })
      }
    } finally {
      setOllamaConnecting(false)
    }
  }
  const promoId = (id: string | null | undefined): string | null =>
    isTrustedSponsorId(id) ? id! : null
  const keyHref = () => {
    const sponsor = promoId(identity)
    if (!sponsor) return null
    return promotionRegisterUrl(sponsor, preset?.registerUrl || '')
  }
  const openKey = () => {
    const sponsor = promoId(identity)
    const href = sponsor ? promotionRegisterUrl(sponsor, preset?.registerUrl || '') : null
    if (!sponsor || !href) return
    trackSponsorLinkOpened({ sponsor, target: 'register', placement: 'import_card', has_tracking_param: hasTrackingParam(href) })
    openExternalLink(href)
  }

  return <div className="ac-import-setup">
    <div>
      <h2>{t('先连接 AI 服务')}</h2>
      <p className="studio-muted">{t('추천 서비스를 고르고 키를 붙여 저장하세요. 그다음 영상을 가져올 수 있습니다.')}</p>
    </div>
    <ol className="ac-import-steps">
      {STEPS.map((name, at) => <li key={name} data-current={name === step ? 'true' : undefined} data-done={at < index ? 'true' : undefined}>{at + 1} {STEP_LABEL[name]()}</li>)}
    </ol>
    {step === 'provider' && <div className="ac-choice-list" role="radiogroup" aria-label={t('서비스 선택')} data-setup-empty={providers.length ? undefined : '1'}>
      {providers.map(id => {
        const row = setupRowMeta(id, language)
        if (!row) return null
        return <button key={id} type="button" role="radio" className="ac-choice" aria-checked={provider === id} onClick={() => { touched.current = true; setProvider(id) }}>
          <span className="ac-choice-text">
            <b>{row.short}{promotionRecommends(id) && <span className="ac-badge">{t('推荐')}</span>}{row.hasSponsor && row.offer && !promotionRecommends(id) && promotionAllowsUpsell(id) && <span className="ac-badge">{row.offer}</span>}</b>
            <span title={row.description}>{row.description}</span>
          </span>
          {provider === id && <Icon.Check />}
        </button>
      })}
    </div>}
    {showZeroKey && <div className="ac-import-zero-key">
      <span className="studio-muted">{t('API 키 없이 빠르게 시작')}</span>
      <div className="studio-actions">
        {ollamaReady && connect.localOllama?.recommended_model && (
          <Btn size="sm" loading={ollamaConnecting} disabled={!connect.settings || connect.saving || ollamaConnecting} onClick={() => void quickConnectOllama()}>
            {t('로컬 Ollama 바로 연결 ({{model}})', { model: connect.localOllama.recommended_model })}
          </Btn>
        )}
        {connect.chatgptSubscriptionAvailable && (
          <Btn size="sm" disabled={connect.saving || ollamaConnecting} onClick={() => navigate('/settings?section=ai&return_import=1&provider=chatgpt_subscription', { state: { settingsEntry: 'home_setup' } })}>
            {t('ChatGPT 구독으로 로그인 (키 불필요)')}
          </Btn>
        )}
      </div>
    </div>}
    {step === 'key' && <label className="studio-field">
      {t('API 키')}
      <input type="password" autoComplete="new-password" aria-label={t('API 키')} placeholder={preset?.placeholder || 'sk-…'} value={apiKey} onChange={event => setApiKey(event.target.value)} />
      {keyHref() && <button type="button" className="studio-link" onClick={openKey}>{t('API 키 받기')}</button>}
    </label>}
    {step === 'connect' && <div>
      <p className="studio-muted">{t('이 제공업체가 지원하는 편집, 화면 분석, 음성 인식, 표지 모델을 설정합니다. 클라우드 음성 인식 시 오디오가 이 제공업체로 전송됩니다.')}</p>
      <p className="studio-muted">{preset?.short}</p>
      {connect.error && <p className="studio-error" role="alert">{connect.error}</p>}
    </div>}
    {keptMaterial && <p className="studio-muted">{t('넣어 둔 링크나 파일은 그대로 남습니다. 연결한 뒤 이어서 가져올 수 있습니다.')}</p>}
    <div className="ac-import-setup-foot">
      <div className="ac-import-setup-side">
        {index > 0 && <Btn variant="text" size="sm" onClick={back}>{t('뒤로')}</Btn>}
        <button type="button" className="studio-link" disabled={exampleBusy} onClick={() => onExample?.()}>{t('먼저 예시 영상으로 결과 보기')}</button>
        {step === 'provider' && <button type="button" className="studio-link" onClick={() => navigate('/settings?section=ai&return_import=1', { state: { settingsEntry: 'home_setup' } })}>{t('설정에서 다른 서비스 선택')}</button>}
      </div>
      {step === 'connect'
        ? <Btn variant="cta" size="sm" loading={connect.saving} disabled={!connect.settings} onClick={() => void save()}>{t('모델 자동 설정')}</Btn>
        : <Btn variant="cta" size="sm" disabled={!connect.settings || (step === 'provider' && !canContinue) || (step === 'key' && !apiKey.trim())} onClick={next}>{t('다음')}</Btn>}
    </div>
  </div>
}

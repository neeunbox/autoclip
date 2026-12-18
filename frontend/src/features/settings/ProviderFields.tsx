import { useState } from 'react'
import { Input, Select } from 'antd'
import { t } from '../../i18n'
import { Btn, Row } from '../../ui'
import { openExternalLink } from '../../utils/externalLinks'
import { trackSponsorLinkOpened } from '../../analytics/events'
import { hasTrackingParam } from '../../analytics/trackingUrl'
import { PROVIDERS, contextHintFor, providerPickerOptions, type ProviderKey } from './providers'
import type { Connection } from './modelSettingsApi'
import { presetKey } from './modelSettingsLogic'
import {
  canEditAddress, hintProviderForKey, keyHintCopy, normalizeCompatibleUrl,
  sponsorKeyLink, validationCopy,
} from './providerAccess'
import { offerPastedKey } from './keyGuideWatch'
import { collapseSpaces, normalizeProviderBaseUrl } from './providerUrl'
import { NEUTRAL_PROVIDER_COPY, isTrustedSponsorId, promotionAllowsUpsell, promotionRegisterUrl } from './sponsorPromoState'
import { rechargeTarget } from '../studio/failureAction'

const ENDPOINT_ERRORS = new Set(['bad_endpoint', 'connection', 'timeout'])
const KEY_ERRORS = new Set(['invalid_key', 'insufficient_quota', 'permission_denied'])

/**
 * Provider picker + credentials for one connection. Local presets need no key.
 * 「API 엔드포인트」is always editable when the preset has (or needs) a Base URL.
 */
export default function ProviderFields({ connection, catalogPreset, ariaPrefix = '', hideProvider, hideValidationError = false, sharedKey, placement, keyHint, onChoose, onEdit }: {
  connection?: Connection
  catalogPreset?: {
    id: string
    dynamic?: boolean
    docs_url?: string
    placeholder?: string
    sponsor?: { register_url: string }
    referral?: string
  }
  ariaPrefix?: string
  hideProvider?: boolean
  /** Suppress inline failed/transient validation copy when the parent renders its own error banner. */
  hideValidationError?: boolean
  /** The key is reused from the main AI service; offer an explicit "edit" instead of a second field. */
  sharedKey?: boolean
  placement: 'settings_model' | 'home_setup'
  keyHint?: string | null
  onChoose: (provider: ProviderKey) => void
  onEdit: (patch: Partial<Connection>) => void
}) {
  const [editShared, setEditShared] = useState(false)
  const key = connection ? presetKey(connection) : undefined
  const preset = key ? PROVIDERS[key] : undefined
  const label = (text: string) => ariaPrefix ? `${ariaPrefix} · ${text}` : text
  const picker = !hideProvider && <Row wide label={t('提供商')} hint={preset?.hint || t('중국 직결, 해외 서비스, 로컬 무료 모델 모두 선택할 수 있습니다. 잘 모르면 「추천」부터 시작하세요.')}>
    <Select aria-label={label(t('提供商'))} value={key} placeholder={t('选择一家 AI 服务')} showSearch optionFilterProp="search" style={{ width: '100%' }} options={providerPickerOptions()}
      onChange={onChoose}
      optionRender={option => { const p = PROVIDERS[option.value as ProviderKey]; const upsell = p.sponsor && promotionAllowsUpsell(p.sponsor.id); return <span>{p.name}{upsell && <small style={{ marginLeft: 8, color: 'var(--sub)', fontWeight: 400 }}>{t('赞助')} · {p.sponsor!.offer}</small>}</span> }} />
  </Row>
  if (!connection) return <>{picker}</>
  const failed = connection.validation_status === 'failed'
  const transient = connection.validation_status === 'transient'
  const errorType = connection.validation_error_type || ''
  const urlInfo = key === 'compatible' ? normalizeCompatibleUrl(connection.base_url) : null
  const liveHint = hintProviderForKey(connection.api_key) || (keyHint as ProviderKey | undefined)
  const showHint = liveHint && liveHint !== key
  const shownError = (urlInfo?.warnings.includes('console_host') && 'console_host')
    || (!hideValidationError && (failed || transient) && errorType)
    || ''
  const keyLink = sponsorKeyLink(key)
  const editKey = (value: string) => {
    const next = value.trim()
    if (next !== (connection.api_key ?? '')) onEdit({ api_key: next || (connection.has_key ? undefined : '') })
  }
  const addressEditable = canEditAddress(key)
  const officialHostsOnly = key === 'deepseek' || key === 'gemini' || key === 'api88' || key === 'infistar'
  const dynamicPreset = catalogPreset?.dynamic ? catalogPreset : undefined
  const dynamicPromoted = dynamicPreset ? promotionAllowsUpsell(dynamicPreset.id) : false
  const dynamicKeyUrl = dynamicPreset && !dynamicPromoted
    ? (dynamicPreset.sponsor?.register_url || dynamicPreset.referral || dynamicPreset.docs_url || '')
    : ''
  const dynamicDocsUrl = dynamicKeyUrl && dynamicPreset?.docs_url && dynamicPreset.docs_url !== dynamicKeyUrl
    ? dynamicPreset.docs_url
    : ''
  return <>
    {picker}
    {!preset?.local && (sharedKey && !editShared
      ? <Row wide label={t('API 키')} hint={t('위의 AI 서비스와 공유하며 보통 변경할 필요가 없습니다.')}>
          <span className="ac-hint">{t('키 재사용 중')}</span>
          <Btn variant="text" size="sm" onClick={() => setEditShared(true)}>{t('키 수정')}</Btn>
        </Row>
      : <Row wide label={t('API 키')} hint={
          preset?.sponsor
            ? (promotionAllowsUpsell(preset.sponsor.id) ? undefined : t(NEUTRAL_PROVIDER_COPY))
            : dynamicPromoted
              ? undefined
              : dynamicKeyUrl
                ? <>{t('공식 사이트에서 생성한 후 여기에 붙여 넣으세요.')} <a className="ac-link" data-testid="dynamic-provider-key-link" href={dynamicKeyUrl} onClick={e => { e.preventDefault(); trackSponsorLinkOpened({ sponsor: dynamicPreset!.id, target: 'referral', placement, has_tracking_param: hasTrackingParam(dynamicKeyUrl) }); openExternalLink(dynamicKeyUrl) }}>{t('API 키 받기')} ↗</a>
                  {dynamicDocsUrl && <> · <a className="ac-link" data-testid="dynamic-provider-docs-link" href={dynamicDocsUrl} onClick={e => { e.preventDefault(); openExternalLink(dynamicDocsUrl) }}>{t('settings.providers.docs')} ↗</a></>}</>
            : preset?.keyUrl
              ? <>{t('공식 사이트에서 생성한 후 여기에 붙여 넣으세요.')} <a className="ac-link" href={preset.keyUrl} onClick={e => { e.preventDefault(); openExternalLink(preset.keyUrl) }}>{t('API 키 받기')} ↗</a>
                {keyLink && keyLink.href !== preset.keyUrl && <> · <a className="ac-link" href={keyLink.href} onClick={e => { e.preventDefault(); openExternalLink(keyLink.href) }}>{keyLink.label} ↗</a></>}
                {preset.referralUrl && <> · <a className="ac-link" data-author-referral="1" href={preset.referralUrl} onClick={e => { e.preventDefault(); trackSponsorLinkOpened({ sponsor: key || connection.provider, target: 'referral', placement, has_tracking_param: hasTrackingParam(preset.referralUrl) }); openExternalLink(preset.referralUrl!) }}>{t('작성자 추천인 링크')} ↗</a></>}</>
              : t('자체 호스팅 서비스는 비워 둘 수 있음')
        }>
          <Input.Password aria-label={label(t('API 키'))} autoComplete="new-password" value={connection.api_key ?? ''}
            status={failed && KEY_ERRORS.has(errorType) ? 'error' : undefined}
            placeholder={connection.has_key ? t('저장됨. 비워 두면 변경하지 않음') : dynamicPreset?.placeholder || preset?.placeholder || 'sk-…'}
            onPaste={event => {
              const text = event.clipboardData?.getData('text') || ''
              if (text && offerPastedKey(text, key || connection.provider, connection.base_url)) event.preventDefault()
            }}
            onChange={e => editKey(e.target.value)}
            onBlur={e => editKey(e.target.value)} />
          {connection.has_key && connection.api_key_masked && !connection.api_key && (
            <span className="ac-hint" data-testid="masked-api-key">{t('저장된 키: {{masked}}', { masked: connection.api_key_masked })}</span>
          )}
          {(() => {
            const promo = isTrustedSponsorId(connection.provider)
              ? connection.provider
              : (dynamicPromoted && dynamicPreset ? dynamicPreset.id : null)
            const fallbackRegisterUrl = preset?.sponsor?.registerUrl || dynamicPreset?.sponsor?.register_url || ''
            const href = promo ? promotionRegisterUrl(promo, fallbackRegisterUrl) : null
            if (!promo || !href) return null
            return (
            <span className="ac-sponsor-inline" data-sponsor={promo}>
              <Btn
                size="sm"
                className="ac-btn--pill"
                onClick={() => {
                  const next = promotionRegisterUrl(promo, fallbackRegisterUrl)
                  if (!next) return
                  trackSponsorLinkOpened({ sponsor: promo, target: 'register', placement, has_tracking_param: hasTrackingParam(next) })
                  openExternalLink(next)
                }}
              >
                {t('settings.providers.one_click')}<span aria-hidden>↗</span>
              </Btn>
            </span>
            )
          })()}
        </Row>)}
    {addressEditable && <Row wide label={t('API 엔드포인트')} hint={[
      officialHostsOnly
        ? (placement === 'home_setup'
          ? t('이 서비스는 공식 API를 사용합니다.')
          : t('이 서비스는 공식 API를 사용합니다. 다른 주소는 서비스 추가에서 설정하세요.'))
        : preset?.local ? t('로컬 서비스는 기본 엔드포인트를 사용하면 됩니다.')
        : connection.base_url ? t('기본값이 입력되어 있으며 변경할 수 있습니다.')
        : t('입력하세요. 보통 /v1로 끝납니다.'),
      contextHintFor(key, connection.base_url),
    ].filter(Boolean).join(' ') || undefined}>
      <Input aria-label={label(t('API 엔드포인트'))} value={connection.base_url}
        status={(urlInfo?.warnings.includes('console_host') || (failed && ENDPOINT_ERRORS.has(errorType))) ? 'error' : undefined}
        placeholder={preset?.local?.baseUrl || (key === 'dashscope' ? 'https://dashscope.aliyuncs.com/api/v1' : 'https://example.com/v1')}
        onChange={e => onEdit({ base_url: collapseSpaces(e.target.value) })}
        onBlur={() => {
          const stripped = key === 'compatible' ? normalizeCompatibleUrl(connection.base_url).url : connection.base_url
          const url = normalizeProviderBaseUrl(stripped, key)
          if (url !== connection.base_url) onEdit({ base_url: url })
        }} />
    </Row>}
    {showHint && <p className="ac-note">
      {keyHintCopy(liveHint)}
      {liveHint !== 'compatible' && liveHint in PROVIDERS && (
        <> <button type="button" className="ac-link-button" data-testid="switch-hinted-provider" onClick={() => onChoose(liveHint)}>{t('{{name}}(으)로 전환', { name: PROVIDERS[liveHint].short })}</button></>
      )}
    </p>}
    {shownError && (
      <p
        className={transient ? 'ac-note' : (failed && errorType === 'insufficient_quota' ? 'ac-note ac-note--warn' : 'ac-note ac-note--error')}
        role={(transient || (failed && errorType === 'insufficient_quota')) ? 'status' : 'alert'}
      >
        {failed && errorType === 'insufficient_quota' ? t('settings.quota_valid_key_recharge') : validationCopy(shownError)}
      </p>
    )}
    {failed && errorType === 'insufficient_quota' && placement === 'home_setup' && (() => {
      const target = rechargeTarget(key, connection.base_url)
      if (!target) return null
      const label = target.displayName ? t('quota.recharge_provider', { name: target.displayName }) : t('충전하기')
      return (
        <p className="ac-note">
          <a
            className="ac-link"
            data-testid="provider-fields-quota-recharge"
            href={target.url}
            onClick={e => {
              e.preventDefault()
              trackSponsorLinkOpened({
                sponsor: target.provider,
                target: 'register',
                placement,
                has_tracking_param: hasTrackingParam(target.url),
              })
              openExternalLink(target.url)
            }}
          >
            {label} ↗
          </a>
        </p>
      )
    })()}
    {failed && keyLink && KEY_ERRORS.has(errorType) && errorType !== 'insufficient_quota' && <p className="ac-note">
      <a className="ac-link" href={keyLink.href} onClick={e => { e.preventDefault(); openExternalLink(keyLink.href) }}>{keyLink.label} ↗</a>
    </p>}
  </>
}

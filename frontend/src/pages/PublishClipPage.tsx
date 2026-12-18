import i18n, { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import { useCallback, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { Select } from 'antd'
import type { PostCopy } from '../features/studio/types'
import './publish-clip.css'
import { outputVariantPublishTarget } from '../features/studio/outputVariantPublish'
import { Btn, Icon, Row, Segmented, StatusDot } from '../ui'
import { openExternalLink } from '../utils/externalLinks'
import { publishGuideHref } from '../publish/guide'
import {
  PlatformAuthDialog,
  PlatformConnectorsDialog,
  type AuthDialogTarget,
} from '../publish/PlatformConnectors'
import { platformLabel, unsupportedPrivatePlatforms, type PublishVisibility } from '../publish/uploadPost'
import { lookupCapability, resolveChannelForPlatform, validatePublishDraft } from '../publish/publishCapabilities'
import { PUBLISHABLE_CATALOG, defaultWhen } from '../features/publish/publishHelpers'
import StudioPublishLink from '../features/publish/StudioPublishLink'
import { usePublishConnectors } from '../features/publish/usePublishConnectors'
import { usePublishCover } from '../features/publish/usePublishCover'
import { usePublishExecution } from '../features/publish/usePublishExecution'
import PublishCoverSection from '../features/publish/PublishCoverSection'
import PublishMediaPreview from '../features/publish/PublishMediaPreview'
import PublishStatusSection from '../features/publish/PublishStatusSection'

export default function PublishClipPage() {
  const { id: projectId = '', clipId = '' } = useParams()
  const { search } = useLocation()
  const studioJobId = /^studio-([a-f0-9]{32})$/.exec(clipId)?.[1]
  if (studioJobId) return <StudioPublishLink key={`${projectId}/${clipId}${search}`} projectId={projectId} jobId={studioJobId} search={search} />
  return <PublishClip key={`${projectId}/${clipId}${search}`} projectId={projectId} clipId={clipId} search={search} />
}

const DOMESTIC_CREATOR_PLATFORMS = [
  { id: 'douyin', labelKey: 'Douyin' },
  { id: 'xiaohongshu', labelKey: 'Xiaohongshu' },
  { id: 'wechat_channels', labelKey: '위챗 채널' },
  { id: 'kuaishou', labelKey: '콰이쇼우' },
] as const

export function PublishClip({
  projectId,
  clipId,
  search,
  preparedPost,
  aspect,
  onDomesticLaunch,
  domesticBusy,
}: {
  projectId: string
  clipId: string
  search: string
  preparedPost?: PostCopy
  aspect?: string
  onDomesticLaunch?: (strategyId: 'douyin' | 'xiaohongshu' | 'wechat_channels' | 'kuaishou') => Promise<void>
  domesticBusy?: string | null
}) {
  const embedded = !!preparedPost
  useTranslation()
  const studioJobId = /^studio-[a-f0-9]{32}$/.test(clipId) ? clipId.slice(7) : null
  const variantTarget = outputVariantPublishTarget(search)
  const navigate = useNavigate()
  const runId = useRef(0)

  const [visibility, setVisibility] = useState<PublishVisibility>('private')
  const [when, setWhen] = useState<'now' | 'later'>('now')
  const [whenValue, setWhenValue] = useState(defaultWhen)
  const [inputTitle, setTitle] = useState('')
  const [inputDescription, setDescription] = useState('')
  const title = preparedPost?.title ?? inputTitle
  const description = preparedPost ? [preparedPost.description, preparedPost.tags.map(tag => `#${tag}`).join(' ')].filter(Boolean).join('\n\n') : inputDescription
  const [subtitles, setSubtitles] = useState(true)
  const [titleCard, setTitleCard] = useState(true)
  const [tiktokConsent, setTiktokConsent] = useState(false)
  const [authDialogTarget, setAuthDialogTarget] = useState<AuthDialogTarget | null>(null)
  const [connectorsOpen, setConnectorsOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleLoadError = useCallback((msg: string) => setError(msg), [])
  const handleClearError = useCallback(() => setError(null), [])

  const connectors = usePublishConnectors({
    projectId,
    clipId,
    embedded,
    runId,
    onLoadError: handleLoadError,
    onClearError: handleClearError,
    onOpenAuthDialog: setAuthDialogTarget,
  })

  const coverState = usePublishCover({
    projectId,
    clipId,
    embedded,
    studioJobId,
    loading: connectors.loading,
    ready: connectors.ready,
    error,
    selected: connectors.selected,
    title,
  })

  const execution = usePublishExecution({
    projectId,
    clipId,
    embedded,
    studioJobId,
    variantTarget,
    runId,
    targetConfirmed: coverState.targetConfirmed,
    selected: connectors.selected,
    bskyConfigured: connectors.bskyConfigured,
    zernioPlatforms: connectors.zernioPlatforms,
    user: connectors.user,
    visibility,
    when,
    whenValue,
    tiktokConsent,
    title,
    description,
    subtitles,
    titleCard,
    biliTid: connectors.biliTid,
    setError,
  })

  const preflight = validatePublishDraft({
    platforms: connectors.selected,
    visibility,
    when,
    scheduledAt: when === 'later' ? whenValue : null,
    title,
    aspect,
    tiktokConsent,
    bskyConfigured: connectors.bskyConfigured,
    zernioPlatforms: connectors.zernioPlatforms,
    capabilities: connectors.capabilities,
  })
  const longYoutube = connectors.selected.includes('youtube') && title.trim().length > 100
  const needsTiktokConsent = preflight.needsTiktokConsent
  const hasPublicOnlySelected = connectors.selected.some((p) =>
    p === 'bluesky'
    || (connectors.zernioPlatforms.includes(p) && p !== 'youtube' && p !== 'tiktok'),
  )
  const upSelected = connectors.selected.filter(
    (p) => p !== 'bilibili' && !(p === 'bluesky' && connectors.bskyConfigured) && !connectors.zernioPlatforms.includes(p),
  )
  const privateBlocksUnsupported =
    visibility === 'private'
    && (connectors.selected.includes('x') || unsupportedPrivatePlatforms(upSelected).length > 0)
  const hasPreflightAlert =
    preflight.privacyBlockedPlatforms.length > 0
    || preflight.scheduleUnsupportedPlatforms.length > 0
    || preflight.scheduleTooSoonPlatforms.length > 0
    || preflight.scheduleTooFarPlatforms.length > 0
  const showMedia = !connectors.loading && coverState.targetConfirmed && !!clipId

  const loadingState = (connectors.loading || (!embedded && coverState.target === 'checking')) && (
    <div className="publish-loading" role="status"><StatusDot tone="accent" label={t('처리 중입니다')} /></div>
  )

  const controls = !connectors.loading && (
    <div className="publish-controls">
      <div className="publish-panel-head">
        <h2>{embedded ? t('publish.composer.auto_publish_title') : t(connectors.ready ? '게시 설정' : '发布账号')}</h2>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Btn size="sm" variant="text" onClick={() => setConnectorsOpen(true)}>{t('publish.connectors.manage_accounts')}</Btn>
          <a href={publishGuideHref(i18n.language)} onClick={(e) => { e.preventDefault(); void openExternalLink(publishGuideHref(i18n.language)) }}>{t('사용 방법')}<Icon.External size={12} /></a>
        </div>
      </div>
      {coverState.target === 'unverified' && (
        <div role="status">
          <p>{t('클립 목록을 모두 불러오지 못했습니다.')}</p>
          <Btn size="sm" onClick={coverState.retryTarget}>{t('재시도')}</Btn>
        </div>
      )}
      {coverState.target === 'missing' && <p role="status">{t('이 프로젝트에 해당 클립이 없습니다.')}</p>}
      {!connectors.ready && !error && (
        <div className="publish-account-setup">
          <p>{t('계정을 연결하면 이 영상을 플랫폼에 게시할 수 있습니다.')}</p>
          <div className="ac-dest-pills" style={{ marginBottom: 12 }}>
            {PUBLISHABLE_CATALOG.map((p) => (
              <button
                key={p}
                type="button"
                className="ac-dest-pill ac-dest-pill--unconnected"
                onClick={() => setAuthDialogTarget(p)}
              >
                + {platformLabel(p)}
              </button>
            ))}
          </div>
          <Btn size="sm" variant="cta" onClick={() => setConnectorsOpen(true)}>{t('게시 계정 설정')}</Btn>
        </div>
      )}
      {embedded && onDomesticLaunch && (
        <div className="studio-composer-domestic" style={{ marginBottom: 14 }}>
          <div className="studio-composer-sec-head">
            <span className="studio-composer-sec-title">{t('publish.composer.domestic_title')}</span>
          </div>
          <div className="studio-composer-domestic-grid">
            {DOMESTIC_CREATOR_PLATFORMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className="studio-composer-dom-btn"
                disabled={!!domesticBusy}
                onClick={() => void onDomesticLaunch(item.id)}
              >
                <span>{t(item.labelKey)}</span>
                <span className="studio-composer-dom-sub">
                  {domesticBusy === item.id ? t('처리 중') : t('publish.composer.domestic_sub')}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="publish-fields">
        {connectors.ready && (
          <>
            {connectors.profiles.length > 0 && (
              <Row label={t('기본 프로필')}>
                {connectors.profiles.length === 1 ? <span>{connectors.user}</span> : <Segmented size="sm" ariaLabel={t('기본 프로필')} value={connectors.user} onChange={connectors.chooseUser}
                  options={connectors.profiles.map((p) => ({ value: p.username, label: p.username }))} />}
              </Row>
            )}
            <Row label={t('选择要发布的平台')} hint={t('publish.connectors.click_to_connect_hint')} stack>
              <div className="ac-dest-pills" role="group" aria-label={t('选择要发布的平台')}>
                {connectors.allCatalogPlatforms.map((p) => {
                  const isConnected = connectors.destinationSet.has(p)
                  const isSelected = connectors.selected.includes(p)
                  const isConflict = isSelected && preflight.privacyBlockedPlatforms.includes(p)
                  const channel = resolveChannelForPlatform(p, {
                    bskyConfigured: connectors.bskyConfigured,
                    zernioPlatforms: connectors.zernioPlatforms,
                  })
                  const cap = lookupCapability(connectors.capabilities, channel, p)
                  const capTag = embedded && isConnected && cap
                    ? (cap.supports_private ? t('publish.composer.cap_private') : t('publish.composer.cap_public_only'))
                    : null
                  return (
                    <button
                      key={p}
                      type="button"
                      className={`ac-dest-pill${isConnected ? '' : ' ac-dest-pill--unconnected'}${isConflict ? ' ac-dest-pill--conflict' : ''}`}
                      aria-pressed={isConnected ? isSelected : undefined}
                      onClick={() => connectors.toggle(p)}
                      disabled={execution.busy}
                    >
                      {isConnected ? <i className="ac-dot ac-dot--ok" aria-hidden /> : <span aria-hidden>+</span>}
                      <span>{platformLabel(p)}</span>
                      {capTag && <span className="ac-dest-pill-tag">{capTag}</span>}
                    </button>
                  )
                })}
              </div>
            </Row>
            {embedded && <div className="studio-composer-divider" aria-hidden="true" />}
            {connectors.configured && connectors.profiles.length > 0 && !connectors.upConnected.length && !connectors.zernioPlatforms.length && !connectors.biliConfigured && !connectors.bskyConfigured && !connectors.reconnect && (
              <p style={{ color: 'var(--ac-sub)', fontSize: 13 }}>{t('이 프로필에 연결된 플랫폼이 없습니다.')}</p>
            )}
            {connectors.reconnect && (
              <p style={{ color: 'var(--ac-sub)', fontSize: 13, margin: '8px 0 0' }}>{t('다시 연결해야 합니다: {{platforms}}', { platforms: connectors.reconnect })}</p>
            )}
            <Row label={t('언제')}>
              <Segmented size="sm" ariaLabel={t('언제')} value={when} onChange={setWhen}
                options={[{ value: 'now', label: t('지금') }, { value: 'later', label: t('예약') }]} />
            </Row>
            {when === 'later' && (
              <Row label={t('보낼 시간을 고르세요')} hint={connectors.selected.includes('bilibili') ? t('Bilibili 예약은 지금으로부터 2시간 이후여야 합니다.') : undefined}>
                <input className="ac-input" style={{ width: 220 }} type="datetime-local" aria-label={t('보낼 시간을 고르세요')} value={whenValue} onChange={(e) => setWhenValue(e.target.value)} />
              </Row>
            )}
            <Row
              label={t('공개 범위')}
              hint={privateBlocksUnsupported ? t('publish.private_x_blocked') : (hasPublicOnlySelected ? t('publish.connectors.public_only_hint') : t('처음에는 나만 볼 수 있게 올립니다. 공개로 바꾸면 계정에 바로 나갑니다.'))}
            >
              <Segmented size="sm" ariaLabel={t('공개 범위')} value={visibility} onChange={setVisibility}
                options={[{ value: 'private', label: t('나만') }, { value: 'public', label: t('공개') }]} />
            </Row>
            {privateBlocksUnsupported && (
              <p role="alert" style={{ marginTop: 8, color: 'var(--ac-error)', fontSize: 13 }}>
                {t('publish.private_x_blocked')}
              </p>
            )}
            {needsTiktokConsent && (
              <label className="studio-branding-option" style={{ marginTop: 8 }}>
                <input
                  type="checkbox"
                  checked={tiktokConsent}
                  disabled={execution.busy}
                  onChange={(e) => setTiktokConsent(e.target.checked)}
                />
                <span>{t('publish.connectors.tiktok_consent_label')}</span>
              </label>
            )}
            {connectors.selected.includes('bilibili') && (
              <Row label={t('视频分区')} hint={t('publish.bili.partition_hint')}>
                <Select
                  className="ac-cal-select"
                  popupClassName="ac-cal-select-popup"
                  popupMatchSelectWidth={false}
                  style={{ width: 220 }}
                  aria-label={t('视频分区')}
                  value={connectors.biliTid}
                  disabled={execution.busy}
                  suffixIcon={<Icon.ChevronDown size={14} />}
                  onChange={(val) => connectors.setBiliTid(Number(val) || 21)}
                  options={connectors.biliPartitions.map((item) => ({ value: item.tid, label: item.name }))}
                />
              </Row>
            )}
            {!embedded && (
              <>
                <Row wide label={t('标题')} hint={longYoutube ? t('YouTube 제목이 100자를 넘으면 자동으로 줄입니다.') : t('비워 두면 클립 제목을 씁니다.')}>
                  <input className="ac-input" aria-label={t('标题')} value={title} onChange={(e) => setTitle(e.target.value)} />
                </Row>
                <Row wide label={t('설명')} hint={t('YouTube, LinkedIn, Facebook, Pinterest, Bilibili에서 사용합니다.')}>
                  <textarea className="ac-input ac-textarea" style={{ minHeight: 88 }} aria-label={t('설명')} value={description} onChange={(e) => setDescription(e.target.value)} />
                </Row>
                <PublishCoverSection
                  selected={connectors.selected}
                  cover={coverState.cover}
                  coverImage={coverState.coverImage}
                  coverTitle={coverState.coverTitle}
                  coverSubtitle={coverState.coverSubtitle}
                  coverBadge={coverState.coverBadge}
                  coverBusy={coverState.coverBusy}
                  coverHint={coverState.coverHint}
                  targetConfirmed={coverState.targetConfirmed}
                  busy={execution.busy}
                  onCoverTitleChange={coverState.setEditedCoverTitle}
                  onCoverSubtitleChange={coverState.setCoverSubtitle}
                  onCoverBadgeChange={coverState.setCoverBadge}
                  onGenerateCover={() => void coverState.generateCover()}
                  onOpenSettings={() => navigate('/settings?section=cover')}
                />
              </>
            )}
          </>
        )}
        {!studioJobId && !embedded && (
          <>
            <Row label={t('자막')} hint={t('이 구간의 자막을 영상에 표시합니다.')}>
              <Segmented size="sm" ariaLabel={t('자막')} value={subtitles ? 'on' : 'off'} onChange={(v) => setSubtitles(v === 'on')}
                options={[{ value: 'on', label: t('표시') }, { value: 'off', label: t('표시 안 함') }]} />
            </Row>
            <Row label={t('오프닝 제목')} hint={t('시작 부분에 약 4초간 제목 문구를 표시합니다.')}>
              <Segmented size="sm" ariaLabel={t('오프닝 제목')} value={titleCard ? 'on' : 'off'} onChange={(v) => setTitleCard(v === 'on')}
                options={[{ value: 'on', label: t('표시') }, { value: 'off', label: t('표시 안 함') }]} />
            </Row>
          </>
        )}
      </div>

      {!studioJobId && !embedded && (
        <p className="ac-sub" style={{ marginTop: 16 }}>
          {t('완성본은 계정을 따릅니다. 세로 계정은 9:16, Bilibili만이면 가로, 가로 해외 계정만이면 원본입니다.')}
        </p>
      )}
      {connectors.ready && hasPreflightAlert && (
        <div className="publish-preflight-alert" role="alert">
          {preflight.privacyBlockedPlatforms.length > 0 && (
            <div className="publish-preflight-item">
              <p>
                {t('publish.composer.private_blocked', {
                  platforms: preflight.privacyBlockedPlatforms.map(platformLabel).join(' · '),
                })}
              </p>
              <div className="publish-preflight-actions">
                <Btn
                  size="sm"
                  disabled={execution.busy}
                  onClick={() => connectors.removePlatforms(preflight.privacyBlockedPlatforms)}
                >
                  {t('publish.composer.remove_unsupported')}
                </Btn>
                <Btn
                  size="sm"
                  variant="cta"
                  disabled={execution.busy}
                  onClick={() => setVisibility('public')}
                >
                  {t('publish.composer.switch_public')}
                </Btn>
              </div>
            </div>
          )}
          {preflight.scheduleUnsupportedPlatforms.length > 0 && (
            <div className="publish-preflight-item">
              <p>
                {t('publish.composer.schedule_unsupported', {
                  platforms: preflight.scheduleUnsupportedPlatforms.map(platformLabel).join(' · '),
                })}
              </p>
            </div>
          )}
          {preflight.scheduleTooSoonPlatforms.length > 0 && (
            <div className="publish-preflight-item">
              <p>
                {t('publish.composer.schedule_too_soon', {
                  platforms: preflight.scheduleTooSoonPlatforms.map((item) => platformLabel(item.platform)).join(' · '),
                })}
              </p>
            </div>
          )}
          {preflight.scheduleTooFarPlatforms.length > 0 && (
            <div className="publish-preflight-item">
              <p>
                {t('publish.composer.schedule_too_far', {
                  platforms: preflight.scheduleTooFarPlatforms.map((item) => platformLabel(item.platform)).join(' · '),
                })}
              </p>
            </div>
          )}
        </div>
      )}
      <PublishStatusSection
        ready={connectors.ready}
        busy={execution.busy}
        savingFile={execution.savingFile}
        targetConfirmed={coverState.targetConfirmed}
        selectedCount={connectors.selected.length}
        submitBlocked={privateBlocksUnsupported}
        preflightBlocked={!preflight.ok}
        when={when}
        phase={execution.phase}
        percent={execution.percent}
        summary={execution.summary}
        results={execution.results}
        error={error}
        pendingRecovery={execution.pendingRecovery}
        hasActiveTracks={execution.hasActiveTracks}
        onPublish={() => void execution.publish()}
        onRetryPending={() => void execution.checkPendingStatus()}
        onViewHistory={() => navigate(`/project/${projectId}/publish`)}
        onViewCalendar={() => navigate(`/calendar?project_id=${encodeURIComponent(projectId)}`)}
      />
      <PlatformAuthDialog
        open={authDialogTarget !== null}
        platform={authDialogTarget}
        overview={connectors.overview}
        onClose={() => setAuthDialogTarget(null)}
        onAuthorized={connectors.handleAuthorized}
      />
      <PlatformConnectorsDialog
        open={connectorsOpen}
        onClose={() => setConnectorsOpen(false)}
        onAuthorized={connectors.handleAuthorized}
      />
    </div>
  )

  if (embedded) return <section className="studio-publish-destinations">{loadingState}{controls}</section>
  return (
    <div className="ac-page publish-clip-page">
      <header>
        <button className="ac-back" onClick={() => navigate(`/project/${projectId}`)}>
          <Icon.Back />{t('프로젝트')}
        </button>
        <h1 className="ac-title">{t('发布')}</h1>
      </header>

      {loadingState}
      <div className="publish-layout">
        {showMedia && (
          <PublishMediaPreview
            projectId={projectId}
            clipId={clipId}
            clipTitle={coverState.clipTitle}
            coverImage={coverState.coverImage}
            savingFile={execution.savingFile}
            busy={execution.busy}
            onDownload={() => void execution.downloadFile()}
          />
        )}
        {controls}
      </div>
    </div>
  )
}

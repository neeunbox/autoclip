import { trackExperience } from '../analytics/experience'
import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import React, { useState, useEffect, useMemo, useRef } from 'react'
import { Switch } from 'antd'
import { acToast } from '../ui/toast'
import { useLocation, useNavigate } from 'react-router-dom'
import { diagnosticsApi, settingsApi } from '../services/api'
import AIModelSettings from '../features/settings/AIModelSettings'
import OutputBrandingSetting from '../features/settings/OutputBrandingSetting'
import OutputCaptionsSetting from '../features/settings/OutputCaptionsSetting'
import ExportDirectorySetting from '../features/settings/ExportDirectorySetting'
import FeedbackDialog from '../components/FeedbackDialog'
import PublishSettings from '../components/PublishSettings'
import { isDesktopMode } from '../utils/desktopMode'
import { openExternalLink } from '../utils/externalLinks'
import { isAnalyticsEnabled, setAnalyticsEnabled } from '../analytics/posthog'
import { useFlag } from '../analytics/flags'
import { getRuntimeInfo } from '../analytics/lifecycle'
import { isCrashReportsEnabled, setCrashReportsEnabled } from '../desktop/sentry'
import { isKeepAwakeEnabled, getKeepAwakeController } from '../features/studio/keepAwake'
import { getAppVersion } from '../desktop/updater'
import { useAppUpdate } from '../desktop/UpdatePrompt'
import { FEEDBACK_DISCUSSIONS_URL, FEEDBACK_ISSUES_URL } from '../analytics/feedback'
import { useTheme } from '../context/ThemeContext'
import { Btn, Icon, Row, Section, Segmented } from '../ui'
import FlagOverrides, { flagOverridesVisible } from '../features/settings/FlagOverrides'
import ObsSettings from '../features/settings/ObsSettings'
import ImportPreferenceSettings from '../features/settings/ImportPreferenceSettings'
import LabsSettings from '../features/settings/LabsSettings'

type SectionKey = 'ai' | 'publish' | 'app' | 'labs' | 'feedback'
const NAV: Array<{ key: SectionKey; label: string }> = [
  { key: 'ai', get label() { return t('settings.providers.nav') } },
  { key: 'publish', get label() { return t("发布") } },
  { key: 'app', get label() { return t("앱") } },
  { key: 'labs', get label() { return t('settings.labs.nav') } },
  { key: 'feedback', get label() { return t("피드백") } },
]
// 예전 링크(프로젝트 카드의 「모델 설정」「전사 설정」 등)도 계속 열리고, 해당 소절로 스크롤됨
const SECTION_ALIASES: Record<string, { section: SectionKey; anchor?: string }> = {
  model: { section: 'ai', anchor: 'ai-defaults' },
  analysis: { section: 'ai', anchor: 'ai-defaults-analysis' },
  vision: { section: 'ai', anchor: 'ai-defaults-vision' },
  speech: { section: 'ai', anchor: 'ai-defaults-transcription' },
  cover: { section: 'ai', anchor: 'ai-defaults-cover' },
  outro: { section: 'app', anchor: 'output-branding-settings' },
  diagnostics: { section: 'app', anchor: 'diagnostics-settings' },
}

// Calm Premium settings — left nav + setting rows (see DESIGN.md → App Layer)
const SettingsPage: React.FC = () => {
  useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const requested = new URLSearchParams(location.search).get('section') || ''
  const labsFlagOn = useFlag('studio_labs_visible') === true
  const [labsUiForced, setLabsUiForced] = useState(false)
  useEffect(() => {
    let alive = true
    settingsApi.getLabs()
      .then((res) => { if (alive && res?.labs_ui_forced === true) setLabsUiForced(true) })
      .catch(() => {})
    return () => { alive = false }
  }, [])
  const labsVisible = labsFlagOn || labsUiForced
  const visibleNav = useMemo(() => NAV.filter((n) => n.key !== 'labs' || labsVisible), [labsVisible])
  const initialSection = useMemo<SectionKey>(() => {
    const resolved = SECTION_ALIASES[requested]?.section || (NAV.find((n) => n.key === requested)?.key as SectionKey) || 'ai'
    return resolved === 'labs' && !labsVisible ? 'ai' : resolved
  }, [requested, labsVisible])
  const [selectedSection, setSelectedSection] = useState<SectionKey>(initialSection)
  const active: SectionKey = selectedSection === 'labs' && !labsVisible ? 'ai' : selectedSection
  const [analyticsOn, setAnalyticsOn] = useState(isAnalyticsEnabled())
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const runtime = getRuntimeInfo()
  const viewedSection = useRef<SectionKey | null>(null)
  useEffect(() => {
    if (viewedSection.current === active) return
    viewedSection.current = active
    trackExperience('settings_section_viewed', { section: active, entry_source: location.state?.settingsEntry === 'home_setup' ? 'home_setup' : 'direct' })
  }, [active])
  useEffect(() => { setSelectedSection(initialSection) }, [initialSection])
  useEffect(() => {
    const anchor = SECTION_ALIASES[requested]?.anchor
    if (!anchor || SECTION_ALIASES[requested]?.section !== active) return
    const timer = window.setTimeout(() => document.getElementById(anchor)?.scrollIntoView({ block: 'start' }), 0)
    return () => window.clearTimeout(timer)
  }, [requested, active])
  return (
    <div className="ac-page">
      <header>
        {/* 상세 페이지와 동일: 페이지 내 뒤로가기, 상단바 로고에 의존하지 않음 */}
        <button className="ac-back" onClick={() => navigate('/')}>
          <Icon.Back />{t("프로젝트")}</button>
        <h1 className="ac-title">{t("설정")}</h1>
        <div className="ac-meta">
          <span className="ac-mono">{runtime.version !== 'unknown' ? `v${runtime.version}` : 'dev'}</span>
          {runtime.os && runtime.os !== 'unknown' && <>
            <span className="dot" />
            <span className="ac-mono">{runtime.arch && runtime.arch !== 'unknown' ? `${runtime.os}/${runtime.arch}` : runtime.os}</span>
          </>}
        </div>
      </header>

      <div className="ac-settings" style={{ marginTop: 36 }}>
        <nav className="ac-settings-nav" aria-label={t("설정 분류")}>
          {visibleNav.map((n) => (
            <button key={n.key} aria-current={active === n.key} onClick={() => {
              const cur = new URLSearchParams(location.search)
              const next = new URLSearchParams({ section: n.key })
              if (cur.get('return_import') === '1') next.set('return_import', '1')
              const returnProject = cur.get('return_project')
              if (returnProject) next.set('return_project', returnProject)
              navigate(`/settings?${next.toString()}`, { replace: true, state: location.state })
            }}>{n.label}</button>
          ))}
        </nav>

        <div className="ac-settings-body">
          <div hidden={active !== 'ai'}>
            <AIModelSettings
              active={active === 'ai'}
              returnToImport={new URLSearchParams(location.search).get('return_import') === '1'}
              requestedSection={requested}
              requestedProvider={new URLSearchParams(location.search).get('provider') || ''}
            />
          </div>

          {/* ---------------- 앱 ---------------- */}
          {active === 'app' && (
            <AppSection analyticsOn={analyticsOn} onAnalyticsChange={(on) => { setAnalyticsEnabled(on); setAnalyticsOn(on) }} />
          )}

          {active === 'publish' && <PublishSettings />}

          {active === 'labs' && labsVisible && <LabsSettings />}

          {/* ---------------- 피드백 ---------------- */}
          {active === 'feedback' && (
            <Section title={t("피드백")} description={t("문제나 필요한 기능을 알려 주세요. 동영상과 API 키를 제외한 실행 환경이 첨부됩니다. 보내면 본문과 선택 연락처가 먼저 PostHog로 간 뒤 GitHub에 공개됩니다. 이메일은 공개되지 않습니다.")}>
              <div className="ac-rows">
                <Row label={t("发送反馈")} hint={t("앱에서 한 줄만 적으면 됩니다. 먼저 PostHog로 전달되고, 문제는 GitHub Issue, 아이디어는 Discussions로 갑니다.")}>
                  <Btn variant="cta" size="sm" style={{ height: 32, fontSize: 13, padding: '0 16px' }} onClick={() => setFeedbackOpen(true)}>
                    <Icon.Chat size={13} />{t("피드백 작성")}</Btn>
                </Row>
                <Row label={t("문제가 생겼을 때")} hint={t("재현할 수 있도록 버전, 플랫폼, 모델을 Issue에 적어 주세요.")}>
                  <Btn size="sm" onClick={() => openExternalLink(FEEDBACK_ISSUES_URL)}>{t("报告问题")}<Icon.External size={12} /></Btn>
                </Row>
                <Row label={t("아이디어와 사용 사례")} hint={t("원하는 기능과 사용 방식은 Discussions에 올려 주세요. 이를 위해 Issue를 만들지 마세요.")}>
                  <Btn size="sm" onClick={() => openExternalLink(FEEDBACK_DISCUSSIONS_URL)}>{t("토론하기")}<Icon.External size={12} /></Btn>
                </Row>
                <Row label={t("현황 및 알려진 문제")} hint={t("릴리스 계획, 알려진 버그, 해결 방법은 고정 Issue에 있습니다.")}>
                  <Btn variant="text" size="sm" onClick={() => openExternalLink('https://github.com/zhouxiaoka/autoclip/issues/96')}>#96 <Icon.External size={12} /></Btn>
                </Row>
              </div>
            </Section>
          )}
        </div>
      </div>

      <FeedbackDialog open={feedbackOpen} onClose={() => setFeedbackOpen(false)} context={{ source: 'settings' }} />
    </div>
  )
}

/* ---------------- 앱 ---------------- */
const AppSection: React.FC<{ analyticsOn: boolean; onAnalyticsChange: (on: boolean) => void }> = ({ analyticsOn, onAnalyticsChange }) => {
  useTranslation()
  const { theme, setTheme } = useTheme()
  const [autostart, setAutostart] = useState(false)
  const [keepAwake, setKeepAwake] = useState(() => isKeepAwakeEnabled())
  const [busy, setBusy] = useState(false)
  const [desktop, setDesktop] = useState(false)
  const [crashOn, setCrashOn] = useState(isCrashReportsEnabled())
  const [helpDiagnostics, setHelpDiagnostics] = useState<boolean | null>(null)
  const [helpError, setHelpError] = useState(false)
  const [helpMedia, setHelpMedia] = useState(true)
  const [helpOriginal, setHelpOriginal] = useState(false)
  const crashPreferenceChanged = useRef(false)
  const [version, setVersion] = useState('')
  const appUpdate = useAppUpdate()

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const isDesktop = await isDesktopMode()
        setDesktop(isDesktop)
        setVersion(await getAppVersion())
        if (isDesktop) {
          const { invoke } = await import('@tauri-apps/api/core')
          setAutostart(Boolean(await invoke('is_autostart_enabled')))
        }
        try {
          const privacy = await settingsApi.getPrivacy()
          // A delayed snapshot must not undo a newer choice or an unmounted page.
          if (active && !crashPreferenceChanged.current && typeof privacy?.crash_reports === 'boolean') {
            setCrashReportsEnabled(privacy.crash_reports)
            setCrashOn(privacy.crash_reports)
          }
        } catch {
          /* 백엔드가 안 떠 있거나 데스크톱 데이터 디렉터리가 아니면 localStorage 사용 */
        }
        try {
          const grant = await diagnosticsApi.consent()
          if (active) {
            setHelpError(false)
            setHelpDiagnostics(grant.diagnostics)
            setHelpMedia(grant.media)
            setHelpOriginal(grant.full_original)
          }
        } catch {
          if (active) setHelpError(true)
        }
      } catch (err) {
        console.error('자동 시작 상태 확인 실패:', err)
      }
    })()
    const refreshDiagnostics = () => {
      diagnosticsApi.consent().then((grant) => {
        if (!active) return
        setHelpError(false)
        setHelpDiagnostics(grant.diagnostics)
        setHelpMedia(grant.media)
        setHelpOriginal(grant.full_original)
      }).catch(() => { if (active) setHelpError(true) })
    }
    if (typeof window === 'undefined') return () => { active = false }
    window.addEventListener('autoclip-diagnostics-consent', refreshDiagnostics)
    return () => { active = false; window.removeEventListener('autoclip-diagnostics-consent', refreshDiagnostics) }
  }, [])

  const toggleAutostart = async (enabled: boolean) => {
    if (!desktop) { acToast.error(t("데스크톱 앱에서만 사용 가능합니다")); return }
    setBusy(true)
    try {
      const { invoke } = await import('@tauri-apps/api/core')
      await invoke(enabled ? 'enable_autostart' : 'disable_autostart')
      setAutostart(enabled)
    } catch (err) {
      console.error('자동 시작 상태 전환 실패:', err)
      acToast.error(t("작업 실패: {{value1}}", { value1: err }))
    } finally {
      setBusy(false)
    }
  }


  const toggleKeepAwake = (enabled: boolean) => {
    setKeepAwake(enabled)
    getKeepAwakeController().onEnabledChange(enabled)
  }

  const saveDiagnostics = async (diagnostics: boolean, media: boolean, fullOriginal: boolean) => {
    setHelpDiagnostics(diagnostics)
    setHelpMedia(media)
    setHelpOriginal(fullOriginal)
    try {
      const saved = await diagnosticsApi.setConsent({
        diagnostics, media, full_original: fullOriginal, informed: true,
      })
      setHelpError(false)
      setHelpDiagnostics(saved.diagnostics)
      setHelpMedia(saved.media)
      setHelpOriginal(saved.full_original)
      if (!saved.diagnostics) acToast.info(t('settings.diagnostics.disabled'))
    } catch {
      acToast.warning(t('진단 설정을 저장하지 못했습니다. 다시 시도하세요.'))
    }
  }

  const toggleCrashReports = async (enabled: boolean) => {
    crashPreferenceChanged.current = true
    setCrashReportsEnabled(enabled)
    setCrashOn(enabled)
    try {
      await settingsApi.updatePrivacy({ crash_reports: enabled })
    } catch {
      acToast.warning(t("화면 설정은 적용되었지만 백엔드 개인정보 설정을 저장하지 못했습니다. 다시 시도하세요."))
    }
  }

  const handleCheckUpdate = async () => {
    if (!desktop && !appUpdate.preview) { acToast.info(t('업데이트 확인은 데스크톱 앱에서만 가능합니다.')); return }
    try {
      const result = await appUpdate.checkNow()
      if (result === 'current') {
        const current = appUpdate.currentVersion || version
        acToast.success(current ? t('최신 버전입니다({{version}}).', { version: current }) : t('최신 버전입니다.'))
      }
    } catch (err) {
      const text = err instanceof Error ? err.message : String(err)
      if (text === 'desktop-only') acToast.info(t('업데이트 확인은 데스크톱 앱에서만 가능합니다.'))
      else acToast.error(t('업데이트 확인 실패: {{error}}', { error: text.split('{{').join('{') }))
    }
  }

  const shownVersion = appUpdate.currentVersion || version
  const versionHint = appUpdate.phase === 'ready' || appUpdate.phase === 'restarting'
    ? t('{{version}}(으)로 업데이트할 수 있습니다', { version: appUpdate.version })
    : appUpdate.phase === 'downloading'
      ? t('{{version}} 준비 중', { version: appUpdate.version })
      : appUpdate.phase === 'failed'
        ? t('업데이트를 마치지 못했습니다: {{error}}', { error: appUpdate.error })
        : shownVersion
          ? t('현재: {{version}}', { version: shownVersion })
          : t('데스크톱 앱에서 GitHub Releases의 업데이트를 확인합니다.')

  return (
    <Section title={t("앱")} description={t("외관, 시작 및 개인정보.")}>
      <div className="ac-rows">
        <Row label={t("외관")} hint={t("첫 실행 시 시스템 설정을 따릅니다.")}>
          <Segmented size="sm" ariaLabel={t("외관")} value={theme} onChange={setTheme} options={[{ value: 'light', label: t("밝게") }, { value: 'dark', label: t("어둡게") }]} />
        </Row>
        <Row label={t("로그인 시 시작")} hint={t("시스템과 함께 시작하며 트레이에서 엽니다. 데스크톱 전용.")}>
          <Switch checked={autostart} onChange={toggleAutostart} loading={busy} disabled={!desktop} />
        </Row>
        <Row label={t("제작 중 절전 방지")} hint={t("제작 중에는 시스템을 깨워 둡니다(화면 꺼짐 허용). 끄면 시스템 일정대로 절전될 수 있어요.")}>
          <Switch checked={keepAwake} onChange={toggleKeepAwake} />
        </Row>
        <div id="output-branding-settings">
          <OutputBrandingSetting />
        </div>
        <OutputCaptionsSetting />
        <ExportDirectorySetting desktop={desktop} />
        {(desktop || appUpdate.preview) && (
          <>
            <Row label={t('버전')} hint={versionHint}>
              {appUpdate.phase === 'ready' || appUpdate.phase === 'restarting' ? (
                <Btn size="sm" variant="cta" loading={appUpdate.phase === 'restarting'} onClick={() => void appUpdate.restart()}>{t('업데이트 후 다시 시작')}</Btn>
              ) : appUpdate.phase === 'downloading' ? (
                <Btn size="sm" onClick={appUpdate.showToast}>{t('진행 상황 보기')}</Btn>
              ) : appUpdate.phase === 'failed' ? (
                <Btn size="sm" onClick={() => void appUpdate.retry()}>{t('재시도')}</Btn>
              ) : (
                <Btn size="sm" loading={appUpdate.phase === 'checking'} onClick={() => void handleCheckUpdate()}>{t('업데이트 확인')}</Btn>
              )}
            </Row>
            <Row label={t('시작 시 업데이트 확인')} hint={t('새 버전이 있으면 알려 줍니다. 같은 버전은 하루에 한 번만. 꺼도 수동으로 확인할 수 있습니다.')}>
              <Switch checked={appUpdate.remindersEnabled} onChange={appUpdate.setRemindersEnabled} />
            </Row>
          </>
        )}
        <Row label={t("익명 사용 통계")} hint={t("기능 사용과 처리 결과를 익명으로 수집합니다. 동영상, 자막, API 키는 제외됩니다. 꺼도 피드백은 보낼 수 있습니다.")}>
          <Switch checked={analyticsOn} onChange={onAnalyticsChange} />
        </Row>
        <Row label={t("충돌 보고서")} hint={t("오류 수정을 위해 충돌 정보를 Sentry로 보냅니다. 동영상, 자막, API 키는 제외되며 주소 미설정 시 전송하지 않습니다.")}>
          <Switch checked={crashOn} onChange={toggleCrashReports} />
        </Row>
        <div id="diagnostics-settings">
        {helpError && <>
          <p className="ac-note">{t('진단 설정을 읽지 못했습니다. 확인하기 전에는 기본값으로 업로드하지 않습니다.')}</p>
          <div style={{ display: 'flex', gap: 8 }}>
            <Btn size="sm" onClick={() => {
              diagnosticsApi.consent().then((grant) => {
                setHelpError(false)
                setHelpDiagnostics(grant.diagnostics)
                setHelpMedia(grant.media)
                setHelpOriginal(grant.full_original)
              }).catch(() => setHelpError(true))
            }}>{t('다시 읽기')}</Btn>
            <Btn size="sm" onClick={() => void saveDiagnostics(false, false, false)}>{t('자동 전송 끄기')}</Btn>
          </div>
        </>}
        {!helpError && helpDiagnostics !== null && <>
          <Row label={t("settings.diagnostics.report")} hint={t("settings.diagnostics.report_hint")}>
            <Switch aria-label={t("settings.diagnostics.report")} checked={helpDiagnostics} onChange={(enabled) => void saveDiagnostics(enabled, enabled ? helpMedia : false, enabled && helpMedia ? helpOriginal : false)} />
          </Row>
          <Row label={t("settings.diagnostics.clip")} hint={t("settings.diagnostics.clip_hint")}>
            <Switch aria-label={t("settings.diagnostics.clip")} checked={helpMedia} disabled={!helpDiagnostics} onChange={(enabled) => void saveDiagnostics(true, enabled, enabled ? helpOriginal : false)} />
          </Row>
          <Row label={t("settings.diagnostics.original")} hint={t("settings.diagnostics.original_hint")}>
            <Switch aria-label={t("settings.diagnostics.original")} checked={helpOriginal} disabled={!helpDiagnostics || !helpMedia} onChange={(enabled) => void saveDiagnostics(true, true, enabled)} />
          </Row>
          <details className="ac-disclosure">
            <summary>{t('settings.diagnostics.privacy')}</summary>
            <p className="ac-note">{t('settings.diagnostics.privacy_use')}</p>
            <p className="ac-note">{t('settings.diagnostics.privacy_content')}</p>
            <p className="ac-note">{t('settings.diagnostics.privacy_video')}</p>
            <p className="ac-note">{t('settings.diagnostics.privacy_stop')}</p>
          </details>
        </>}
        </div>
      </div>
      <div style={{ marginTop: 'var(--ac-space-3xl)' }}>
        {desktop && <ObsSettings />}
        <ImportPreferenceSettings />
        {flagOverridesVisible() && <FlagOverrides />}
      </div>
    </Section>
  )
}

export default SettingsPage

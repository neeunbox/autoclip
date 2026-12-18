'use strict'

const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const React = require('react')
const { loadTs } = require('./load-ts.cjs')

const root = path.resolve(__dirname, '..')
const src = path.join(root, 'src')

const t = (key, values) => (
  values
    ? String(key).replace(/\{\{(\w+)\}\}/g, (_, k) => String(values[k] ?? ''))
    : String(key)
)
const i18nStub = { t, getLocale: () => 'zh' }

function flatten(node, out = []) {
  if (!node || typeof node !== 'object') return out
  if (Array.isArray(node)) {
    for (const item of node) flatten(item, out)
    return out
  }
  out.push(node)
  if (node.props?.children !== undefined) flatten(node.props.children, out)
  return out
}

function textOf(node) {
  if (node == null || typeof node === 'boolean') return ''
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (typeof node === 'object') {
    if (typeof node.type === 'function') return textOf(node.type(node.props || {}))
    return textOf(node.props?.children)
  }
  return ''
}

test('UX-1: TranscriptionGatePrompt suppresses silent background warmup failures', () => {
  const Prompt = loadTs(path.join(src, 'features/studio/TranscriptionGatePrompt.tsx'), {
    '../../i18n': i18nStub,
    '../../ui': { Btn: props => React.createElement('button', props, props.children) },
    './importReadiness': {
      CLOUD_TRANSCRIPTION_DESTINATION: '/settings?section=ai&provider=cloud',
      repairDestination: () => '/settings?section=speech',
    },
  }, path.join(src, 'features/studio')).default

  for (const phase of ['installing', 'downloading', 'failed', 'timeout']) {
    const tree = Prompt({
      state: { phase, percent: null, background: true },
      busy: false,
      onInstall: () => {},
      onRetry: () => {},
      onContinue: () => {},
      navigate: () => {},
    })
    assert.equal(tree, null, `background ${phase} must stay hidden`)
  }

  const explicitFailure = Prompt({
    state: { phase: 'failed', percent: null, background: false },
    busy: false,
    onInstall: () => {},
    onRetry: () => {},
    onContinue: () => {},
    navigate: () => {},
  })
  assert.ok(explicitFailure, 'user-triggered failure must be shown')
  assert.match(textOf(explicitFailure), /설치 또는 모델 다운로드에 실패/)
})

test('UX-2: UrlPreview without onConfirm avoids competing dual primary CTAs while preserving dismiss & 30m option', () => {
  const UrlPreview = loadTs(path.join(src, 'features/studio/UrlPreview.tsx'), {
    '../../i18n': i18nStub,
    '../../ui': { Btn: props => React.createElement('button', { 'data-variant': props.variant, ...props }, props.children) },
    './etaModel': { estimate: () => ({ etaMin: 3 }) },
    './importReadiness': { transcriptionEtaMinutes: () => 5 },
    './planningCopy': { VISUAL_SOURCE_TOO_LONG_MESSAGE: 'too_long' },
    './types': { FIRST_WINDOW_END_SEC: 1800 },
  }, path.join(src, 'features/studio')).default

  const tree = UrlPreview({
    preview: {
      title: 'Demo Video',
      duration: 2400,
      preview_route: 'local_transcription',
    },
    onConfirmFirstWindow: () => {},
    onDismiss: () => {},
  })
  const buttons = flatten(tree).filter(n => n.type === 'button' || typeof n.type === 'function')
  const labels = buttons.map(b => textOf(b))
  assert.ok(!labels.includes('확인하고 다운로드 시작'), 'no redundant solid-black confirm button when parent owns submit CTA')
  assert.ok(labels.includes('처음 30분만'), 'secondary 30m option still renders for long local ASR')
  assert.ok(labels.includes('다른 링크'), 'dismiss button stays available')
})

test('UX-3b: validationCopy avoids telling users to go to Settings while already in Settings', () => {
  const access = loadTs(path.join(src, 'features/settings/providerAccess.ts'), {
    '../../i18n': i18nStub,
  }, path.join(src, 'features/settings'))

  const msg1 = access.validationCopy('invalid_key')
  const msg2 = access.validationCopy('invalid_key', 'API 키가 잘못되었거나 만료되었습니다. 설정에서 업데이트한 뒤 다시 시도하세요.')
  assert.equal(msg1, 'settings.providers.invalid_key_inline')
  assert.equal(msg2, 'settings.providers.invalid_key_inline')
  assert.doesNotMatch(msg1, /설정에서/)
})

test('UX-3d/3e/3a/3c: Settings source contracts (cover gap, arch unknown, return_import catalog priority & explicit stay error)', () => {
  const settingsPage = fs.readFileSync(path.join(src, 'pages/SettingsPage.tsx'), 'utf8')
  assert.match(settingsPage, /runtime\.arch !== 'unknown'/, 'SettingsPage omits /unknown arch')

  const defaultModels = fs.readFileSync(path.join(src, 'features/settings/DefaultModels.tsx'), 'utf8')
  assert.match(defaultModels, /gap:\s*8.*표지 제작 방식/, 'cover design mode label has horizontal gap')

  const aiSettings = fs.readFileSync(path.join(src, 'features/settings/AIModelSettings.tsx'), 'utf8')
  assert.match(aiSettings, /const prioritizeCatalog = !hasConfiguredProvider/)
  assert.match(aiSettings, /가져오기를 계속하려면 먼저 AI 서비스를 테스트해 활성화하거나 기본 분석 모델을 선택하세요\./)
})

test('UX-4b: ProviderFields hides dead-end Add Provider hint in home_setup onboarding modal, keeps it in settings', () => {
  const ProviderFields = loadTs(path.join(src, 'features/settings/ProviderFields.tsx'), {
    '../../i18n': i18nStub,
    '../../ui': {
      Btn: props => React.createElement('button', props, props.children),
      Row: props => React.createElement('div', { 'data-label': props.label, 'data-hint': typeof props.hint === 'string' ? props.hint : '' }, props.hint, props.children),
    },
    'antd': {
      Input: Object.assign(props => React.createElement('input', props), { Password: props => React.createElement('input', props) }),
      Select: props => React.createElement('select', props),
    },
    '../../utils/externalLinks': { openExternalLink: () => {} },
    '../../analytics/events': { trackSponsorLinkOpened: () => {} },
    './keyGuideWatch': { offerPastedKey: () => false },
    '../studio/failureAction': { rechargeTarget: () => null },
  }, path.join(src, 'features/settings')).default

  const connection = {
    id: 'conn-ds',
    provider: 'deepseek',
    name: 'DeepSeek',
    base_url: 'https://api.deepseek.com/v1',
    api_key: '',
    has_key: false,
  }

  const origUseState = React.useState
  React.useState = init => [typeof init === 'function' ? init() : init, () => {}]
  try {
    const onboardingTree = ProviderFields({
      connection,
      hideProvider: true,
      placement: 'home_setup',
      onChoose: () => {},
      onEdit: () => {},
    })
    const onboardingText = textOf(onboardingTree)
    assert.match(onboardingText, /이 서비스는 공식 API를 사용합니다\./)
    assert.doesNotMatch(onboardingText, /서비스 추가/, 'onboarding modal must not reference nonexistent Add Provider button')

    const settingsTree = ProviderFields({
      connection,
      hideProvider: true,
      placement: 'settings_model',
      onChoose: () => {},
      onEdit: () => {},
    })
    assert.match(textOf(settingsTree), /서비스 추가/, 'settings page keeps Add Provider hint')
  } finally {
    React.useState = origUseState
  }

  const firstRunSrc = fs.readFileSync(path.join(src, 'features/settings/FirstRunSetup.tsx'), 'utf8')
  assert.match(firstRunSrc, /connecting && sponsorName\s*\?\s*t\('\{\{name\}\} 연결'/, 'Onboarding step 2 title shows selected provider name')
})

test('UX-5: selected template card does not apply vertical translateY shift in quick-output.css', () => {
  const css = fs.readFileSync(path.join(src, 'features/studio/styles/quick-output-style-picker.css'), 'utf8')
  assert.doesNotMatch(css, /\.studio-style-card\.is-selected[^{]*\{[^}]*translateY/, 'selected card must stay aligned on baseline')
})

test('UX-6: FullTranscriptEditor hides left timestamp gutter when no timestamps are populated', () => {
  const FullTranscriptEditor = loadTs(path.join(src, 'features/studio/editor/FullTranscriptEditor.tsx'), {
    '../../../i18n': i18nStub,
    '../../../ui': { fmtDuration: sec => `00:0${Math.floor(sec)}` },
    './virtualTimeline': {
      transcriptRows: (value, cues) => value.split('\n').map((text, idx) => ({ text, cue: cues[idx] || null })),
    },
  }, path.join(src, 'features/studio/editor')).default

  // Mock React hooks for shallow invocation
  const origUseRef = React.useRef
  const origUseState = React.useState
  const origUseMemo = React.useMemo
  const origUseLayoutEffect = React.useLayoutEffect
  React.useRef = init => ({ current: init })
  React.useState = init => [typeof init === 'function' ? init() : init, () => {}]
  React.useMemo = fn => fn()
  React.useLayoutEffect = () => {}
  try {
    const emptyTree = FullTranscriptEditor({
      value: '첫 문장\n둘째 문장',
      cues: [{ id: '1', start: 0, end: 2, text: '첫 문장' }],
      getSubtitlePosition: () => null,
      currentTime: 0,
      invalid: false,
      onChange: () => {},
      onCommit: () => {},
      onPlaySubtitle: () => {},
    })
    assert.match(emptyTree.props.className, /is-no-gutter/)
    const emptyGutters = flatten(emptyTree).filter(n => n.props?.className === 'studio-wb-transcript-gutter')
    assert.equal(emptyGutters.length, 0, 'empty timestamp gutter must not render')

    const populatedTree = FullTranscriptEditor({
      value: '첫 문장',
      cues: [{ id: '1', start: 0, end: 2, text: '첫 문장' }],
      getSubtitlePosition: () => ({ clipTime: 0, sourceTime: 0 }),
      currentTime: 0,
      invalid: false,
      onChange: () => {},
      onCommit: () => {},
      onPlaySubtitle: () => {},
    })
    assert.doesNotMatch(populatedTree.props.className, /is-no-gutter/)
    const populatedGutters = flatten(populatedTree).filter(n => n.props?.className === 'studio-wb-transcript-gutter')
    assert.equal(populatedGutters.length, 1, 'populated timestamp gutter renders normally')
  } finally {
    React.useRef = origUseRef
    React.useState = origUseState
    React.useMemo = origUseMemo
    React.useLayoutEffect = origUseLayoutEffect
  }
})

test('UX-7: legacy copy cleaned up, splitter grip added, and all 20 locales carry new keys', () => {
  const projectCard = fs.readFileSync(path.join(src, 'components/ProjectCard.tsx'), 'utf8')
  assert.doesNotMatch(projectCard, /t\("클립: {{count}}"|t\("모음: {{count}}"/, 'ProjectCard drops legacy 클립/모음 counts')
  assert.match(projectCard, /t\('완성 영상: {{count}}'/)

  const publishList = fs.readFileSync(path.join(src, 'pages/PublishListPage.tsx'), 'utf8')
  assert.doesNotMatch(publishList, /클립을 열어 거기에서 게시하세요\./)
  assert.match(publishList, /완성 영상에서 게시를 여세요\./)

  const divider = fs.readFileSync(path.join(src, 'features/studio/editor/EditorPanelDivider.tsx'), 'utf8')
  assert.match(divider, /studio-wb-panel-divider-grip/)

  const localesDir = path.join(src, 'i18n/locales')
  const localeFiles = fs.readdirSync(localesDir).filter(f => f.endsWith('.json'))
  assert.equal(localeFiles.length, 21)
  const requiredKeys = [
    'settings.providers.invalid_key_inline',
    '이 서비스는 공식 API를 사용합니다.',
    '가져오기를 계속하려면 먼저 AI 서비스를 테스트해 활성화하거나 기본 분석 모델을 선택하세요.',
    '완성 영상: {{count}}',
    '완성 영상에서 게시를 여세요.',
  ]
  for (const file of localeFiles) {
    const data = JSON.parse(fs.readFileSync(path.join(localesDir, file), 'utf8'))
    for (const key of requiredKeys) {
      assert.ok(typeof data[key] === 'string' && data[key].trim().length > 0, `${file} missing ${key}`)
    }
  }
})

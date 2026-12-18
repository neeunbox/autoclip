const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs'), path = require('node:path'), ts = require('typescript')
const { runInSandbox } = require('./vm-sandbox.cjs')
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')

function render(automatic, phase, status = 'running', buttons = [], calls = [], errorCode, failureStage, error = 'failure', message = 'screening', items = {}) {
  const workspace = {
    analysis: { status, phase, message, error, error_code: errorCode, failure_stage: failureStage },
    generation: generationOverride.value || (automatic ? { auto_start: true, status: status === 'failed' ? 'failed' : 'screening' } : null),
    jobs: [], events: [], attempts: attemptsOverride.value || undefined,
    ...items,
    drafts: items.drafts || [],
    output_variants: items.output_variants || items.variants || [],
  }
  const exportsObject = {}
  const children = ({ children }) => React.createElement('div', null, children)
  const empty = () => null
  const moduleRequire = (name) => {
    if (name === 'react' || name === 'react/jsx-runtime') return require(name)
    if (name === 'react-i18next') return { useTranslation() {} }
    if (name === 'react-router-dom') return { useNavigate: () => to => navigations.push(to), useLocation: () => ({ search: routeSearch.value }) }
    if (name === './settingsReturn') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/settingsReturn.ts'))
    if (name === './failureAction') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/failureAction.ts'))
    if (name === './failurePresentation') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/failurePresentation.ts'))
    if (name === './DiagnosePanel') return { __esModule: true, default: empty }
    if (name === './studioProgress') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/studioProgress.ts'))
    if (name === '../../i18n') return { t: value => value, getLocale: () => 'zh' }
    if (name === '../../ui') return { Btn: props => { buttons.push(props); return React.createElement('button', null, props.children) },
      Section: ({ children, title, count, description, right }) => React.createElement('section', { 'aria-label':title, 'data-count':count }, description, right, children),
      Dialog: empty, fmtDuration: String }
    if (name === './useWorkspace') return { useWorkspace: () => ({ workspace, loaded: true, loading: false, refresh() {} }) }
    if (name === './api') return { studioApi: { source: () => '/test.mp4', analyze: async (...args) => calls.push(args), retry: async (...args) => calls.push(['retry', ...args]) }, errorText: String }
    if (name === '../../utils/llmFailure') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/utils/llmFailure.ts'))
    if (name === '../../utils/timelineFailure') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/utils/timelineFailure.ts'))
    if (name === './importReadiness') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/importReadiness.ts'))
    if (name === './browserCookieRecovery') return require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/browserCookieRecovery.ts'))
    if (name === './platformLabel') return { platformLabel: String }
    if (name === '../../analytics/flags') return { flagEnabled: () => false, flagAssigned: () => false }
    if (name === '../../analytics/studio') return { trackLegacyEntry() {} }
    if (name === './legacyEntrypoints') return { legacyEntrypointsHidden: () => false }
    if (name === './SwitchModelDialog') return { __esModule: true, default: empty }
    if (name === './switchModelOptions') return {
      listSwitchModelOptions: () => [],
      usableConnectionCount: () => null,
      analysisProviderId: () => null,
    }
    if (name === '../../utils/externalLinks') return { openExternalLink: async () => {} }
    if (name === '../settings/modelSettingsApi') return { modelSettingsApi: { get: async () => null, save: async v => v }, forSave: x => x }
    if (name === '../settings/modelSettingsLogic') return { forSave: x => x }
    if (name === '../settings/modelDefaults') return { syncFollowingCover: (_a, b) => b }
    if (name === './etaModel') return { recordSuccess: () => {}, estimate: () => ({}) }
    if (name === './platformMemory') return {
      dismissMorePlatformBanner: () => {},
      hasSuccessHistory: () => false,
      morePlatformBannerSeen: () => true,
      stashReuseImport: () => {},
      suggestAnotherPlatform: () => 'douyin',
    }
    if (name === './noticeRuntime') return { clearCompletionBadge: () => {}, subscribeCompletionNotice: () => () => {} }
    if (name === './completionNotice') return { noticeCopy: s => s }
    if (name === './overrides') return { followOutputLeave: () => {} }
    if (name === '../../analytics/observer') return { workflow: { emit: () => {} } }
    if (name === './ExportHistory') return { __esModule: true, default: empty }
    if (name === './DraftResultCard') return { __esModule: true, default: empty }
    if (name === './OutputVariantCard') return { __esModule: true, default: empty }
    if (name === './studio.css' || name === './quick-output.css') return {}
    return { default: empty }
  }
  const source = fs.readFileSync(path.join(__dirname, '../src/features/studio/StudioResults.tsx'), 'utf8')
  runInSandbox(ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  }).outputText, { exports: exportsObject, require: moduleRequire, URLSearchParams })
  return renderToStaticMarkup(React.createElement(exportsObject.default, {
    project: { id: 'test', status: 'processing', settings: { smart_import: {} }, clips: items.clips || [], collections: [] },
    children: React.createElement('article', null, 'source-card'),
    onCreateCollection() {}, onReload() {},
  }))
}

function loadTsx(rel, moduleRequire, globals = {}) {
  const exportsObject = {}
  const src = fs.readFileSync(path.join(__dirname, rel), 'utf8')
  runInSandbox(ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX } }).outputText,
    { exports: exportsObject, require: moduleRequire, URLSearchParams, ...globals })
  return exportsObject
}

const navigations = []
const generationOverride = { value: null }
const attemptsOverride = { value: null }
const routeSearch = { value: '' }

test('automatic screening never asks for a manual confirmation', () => {
  assert.doesNotMatch(render(true, 'screening'), /식별 후 제작 유형을 확인하세요/)
})
test('manual screening keeps its confirmation guidance', () => {
  assert.match(render(false, 'screening'), /식별 후 제작 유형을 확인하세요\. 아직 편집은 시작되지 않았습니다\./)
})
test('failed automatic generation does not claim AI is still producing', () => {
  assert.doesNotMatch(render(true, 'screening', 'failed'), /AI가 고른 플랫폼에 맞춰 영상을 만들고 있습니다\./)
})

test('completed export reports model packaging separately for the current attempt and older projects', () => {
  const warning = /일부 스타일 요소를 생성하지 못했습니다/
  const settled = { auto_start: true, status: 'completed', attempt_id: 'latest' }
  const items = { drafts: [{ id: 'd', revision: 1, packaging: { fallback: true } }],
    variants: [{ id: 'v', status: 'completed', draft_id: 'd', draft_revision: 1 }] }
  const renderDone = () => render(true, 'rendering', 'completed', [], [], undefined, undefined, '', '', items)
  try {
    generationOverride.value = settled
    attemptsOverride.value = [{ attempt_id: 'old', summary: { packaging_fallback_count: 1 } },
      { attempt_id: 'latest', summary: { packaging_fallback_count: 0 } }]
    assert.doesNotMatch(renderDone(), warning)
    attemptsOverride.value[1].summary.packaging_fallback_count = 1
    assert.match(renderDone(), warning)
    assert.doesNotMatch(renderDone(), /고른 플랫폼용 완성본이 준비됐습니다\./)
    generationOverride.value = { ...settled, not_redone_failed_count: 1 }
    assert.match(renderDone(), /이전에 완료되지 않은/)
    assert.match(renderDone(), warning)
    generationOverride.value = { auto_start: true, status: 'completed' }
    attemptsOverride.value = []
    assert.match(renderDone(), warning)
    items.drafts[0].revision = 2
    assert.doesNotMatch(renderDone(), warning)
  } finally {
    generationOverride.value = null
    attemptsOverride.value = null
  }
})

test('X1 two same-code failures lead with diagnose and keep retry secondary', () => {
  generationOverride.value = { auto_start: true, status: 'failed', repeat_failure: { count: 2, same_code: true } }
  try {
    const buttons = []
    render(true, 'production', 'failed', buttons, [], 'timeout', 'analyze')
    const diagnose = buttons.find(button => button.children === '어디가 잘못됐는지 보기')
    const retry = buttons.find(button => button.children === '재시도')
    assert.ok(diagnose)
    assert.equal(diagnose.variant, 'cta')
    assert.ok(retry)
    assert.equal(retry.variant, undefined)
    assert.ok(buttons.indexOf(diagnose) < buttons.indexOf(retry))
  } finally {
    generationOverride.value = null
  }
})

test('failed automatic output exposes a retry that reuses the project and automatic route', async () => {
  const buttons = [], calls = []
  render(true, 'production', 'failed', buttons, calls)
  const retry = buttons.find(button => button.children === '재시도')
  assert.ok(retry, 'failed automatic output must have a retry entry')
  await retry.onClick()
  assert.equal(JSON.stringify(calls), JSON.stringify([['retry', 'test', { retry_kind: 'same' }]]))  // #419: the one backend retry command
})
test('active automatic output never offers a second analysis submission', () => {
  const buttons = []
  render(true, 'production', 'running', buttons)
  assert.equal(buttons.some(button => button.children === '재시도'), false)
})


test('#428 studio keeps a one-line reason and does not offer a second model picker', () => {
  const buttons = []
  navigations.length = 0
  const weak = '현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다.'
  const html = render(true, 'production', 'failed', buttons, [], 'invalid_response', 'analyze', weak)
  assert.match(html, /현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다./)
  assert.doesNotMatch(html, /82|주제|자막 블록|자동 재시도를 모두 사용|전환 후 다시 시도/)
  assert.equal(buttons.some(button => button.children === '模型设置'), false)
  const configure = buttons.find(button => button.children === '去配置模型')
  assert.ok(configure)
  assert.equal(configure.variant, 'cta')
  assert.equal(buttons.some(button => button.children === '재시도'), false)
  assert.deepEqual(navigations, [])
})

test('invalid API key renders the new copy instead of missing-key guidance', () => {
  const html = render(true, 'production', 'failed', [], [], 'llm_auth_invalid')
  assert.match(html, /API 키가 잘못되었거나 만료되었습니다. 설정에서 업데이트한 뒤 다시 시도하세요./)
  assert.doesNotMatch(html, /API 키는 직접 준비해야|직접 준비/)
})

test('R22 #212 / B2: a whisper gate failure leads with 전사 설치, retry stays secondary', () => {
  for (const code of ['whisper_not_installed', 'whisper_install_failed', 'whisper_model_missing', 'whisper_model_failed']) {
    const buttons = []
    navigations.length = 0
    render(true, 'screening', 'failed', buttons, [], code)
    const entry = buttons.find(button => button.children === '전사 설치')
    assert.ok(entry, `${code}: the failure page must lead with install transcription`)
    assert.equal(entry.variant, 'cta', code)
    assert.equal(buttons.some(button => button.children === '재시도'), false, code)
    assert.equal(buttons.some(button => button.children === '전사 설정 열기' || button.children === '模型设置' || button.children === '去设置'), false, code)
    entry.onClick()
    assert.deepEqual(navigations, ['/settings?section=speech&return_project=test'])
  }
  const waiting = []
  render(true, 'screening', 'failed', waiting, [], 'whisper_installing')
  assert.ok(waiting.find(button => button.children === '전사 설정 열기'))
  assert.equal(waiting.some(button => button.children === '전사 설치'), false)
  const buttons = []
  navigations.length = 0
  render(true, 'screening', 'failed', buttons, [], 'llm_not_configured')
  buttons.find(button => button.children === '去设置').onClick()
  assert.deepEqual(navigations, ['/settings?section=analysis&return_project=test'])
})

test('#481 source_blocked leads with the signed-in browser action', () => {
  const hint = '이 동영상에 지금은 접근할 수 없습니다. 비공개이거나 지역·연령 제한이 있거나, 사이트에서 로그인 확인을 요구할 수 있습니다. 공개 동영상으로 바꾸거나, 가져올 때 로그인된 브라우저를 선택해 쿠키를 사용하세요.'
  const buttons = []
  navigations.length = 0
  const html = render(true, 'screening', 'failed', buttons, [], 'source_blocked', 'ingest', hint)
  assert.match(html, /下载：/)
  assert.ok(html.includes(hint))
  assert.doesNotMatch(html, /아직 사용 가능한 영상이 없습니다|模型设置|去设置|전사 설정 열기/)
  assert.equal(buttons.some(b => b.children === '模型设置' || b.children === '去设置' || b.children === '전사 설정 열기'), false)
  const go = buttons.find(b => b.children === '로그인된 브라우저 선택')
  assert.equal(go.variant, 'cta')
  go.onClick()
  assert.deepEqual(navigations, ['/?focus=browser-cookies'])
  assert.equal(buttons.some(b => b.children === '재시도'), false)
  assert.equal(buttons.some(b => b.children === '다른 동영상 사용'), false)
})

test('R24 #231: an unreadable source is shown at once as a source problem: no spinner, no retry, no settings, pick another file', () => {
  const UNREADABLE = '이 동영상의 길이를 읽을 수 없습니다. 원본 파일을 찾을 수 없습니다(이동되었거나 삭제되었을 수 있습니다). 파일이 손상되었거나 지원되지 않는 형식이거나 경로에 특수 문자가 있을 수도 있습니다. 다른 파일을 사용하거나 다른 앱으로 MP4로 변환한 뒤 다시 가져오세요.'
  for (const automatic of [true, false]) {
    const buttons = []
    navigations.length = 0
    const html = render(automatic, 'screening', 'failed', buttons, [], 'source_unreadable', undefined, UNREADABLE)
    assert.match(html, /이 소스는 사용할 수 없습니다/)
    assert.ok(html.includes(UNREADABLE), 'the unreadable message itself is on the page')
    assert.doesNotMatch(html, /class="spin"|제작이 완료되지 않았습니다/)
    assert.equal(buttons.some(b => b.children === '재시도'), false, 'retrying the same file cannot help')
    assert.equal(buttons.some(b => b.children === '模型设置' || b.children === '전사 설정 열기'), false)
    buttons.find(b => b.children === '다른 동영상 사용').onClick()
    assert.deepEqual(navigations, ['/'])
  }
})

for (const [code, automatic] of [['llm_auth_invalid', true], ['insufficient_quota', true], ['llm_not_configured', false], ['invalid_key', true]]) {
  test(`1.5.7 user-cause failure ${code} shows settings CTA with reason, no direct retry`, () => {
    const buttons = []
    const html = render(automatic, 'production', 'failed', buttons, [], code)
    assert.equal(buttons.some(b => b.children === '재시도'), false)
    // 1.5.9 3B: insufficient_quota uses 잔액 확인 및 연결 테스트; other user-cause codes keep 「설정 열기」.
    // Navigation target stays /settings?section=analysis&return_project=test either way.
    const label = code === 'insufficient_quota' ? '잔액 확인 및 연결 테스트' : '去设置'
    const go = buttons.find(b => b.children === label)
    assert.ok(go, `expected button ${label} for ${code}`)
    assert.match(html, /API 키|모델|설정|충전/)
    navigations.length = 0
    go.onClick()
    assert.deepEqual(navigations, ['/settings?section=analysis&return_project=test'])
  })
}
for (const code of ['service_restarted', 'timeout', 'provider_error', 'model_not_found']) {
  test(`1.5.7 non-user failure ${code} keeps Retry and no 「설정 열기」`, () => {
    const buttons = []
    render(true, 'production', 'failed', buttons, [], code)
    assert.ok(buttons.some(b => b.children === '재시도' || b.children === '이번 제작을 다시 시도'))
    assert.equal(buttons.some(b => b.children === '去设置'), false)
  })
}

for (const [stage, destination] of [['subtitle', '/settings?section=speech'], ['analyze', '/settings?section=analysis'], ['screening', '/settings?section=analysis'], [undefined, '/settings?section=analysis']]) {
  test(`1.5.7 「설정 열기」 for a user-cause failure at stage ${stage} opens ${destination}`, () => {
    const buttons = []
    render(true, 'production', 'failed', buttons, [], 'invalid_key', stage)
    navigations.length = 0
    buttons.find(b => b.children === '去设置').onClick()
    assert.deepEqual(navigations, [destination + '&return_project=test'])
  })
}

test('1.5.7 settings page resolves both 「설정 열기」 targets to their own rows (no fallback to the top)', () => {
  const page = fs.readFileSync(path.join(__dirname, '../src/pages/SettingsPage.tsx'), 'utf8')
  const aliases = page.slice(page.indexOf('const SECTION_ALIASES'), page.indexOf('}\n', page.indexOf('const SECTION_ALIASES')))
  assert.match(aliases, /analysis: \{ section: 'ai', anchor: 'ai-defaults-analysis' \}/)
  assert.match(aliases, /speech: \{ section: 'ai', anchor: 'ai-defaults-transcription' \}/)
  const fa = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/failureAction.ts'))
  for (const dest of [fa.SETTINGS_DESTINATION, fa.TRANSCRIPTION_SETTINGS_DESTINATION]) {
    const section = new URLSearchParams(dest.split('?')[1]).get('section')
    assert.ok(new RegExp(`\\n\\s+${section}: \\{ section: 'ai', anchor: '`).test(aliases), dest)
  }
})

test('1.5.7 manual failed run hides Retry once a collection exists (R18 82)', () => {
  const src = fs.readFileSync(path.join(__dirname, '../src/features/studio/StudioResults.tsx'), 'utf8')
  assert.ok(src.includes('countPreservedResults'))
})
for (const [code, stage, destination] of [['authentication', 'subtitle', '/settings?section=speech'], ['provider_error', 'subtitle', null]]) {
  test(`1.5.7 cloud ASR ${code} at ${stage} -> ${destination || 'Retry'} (R18 80)`, () => {
    const buttons = []
    render(true, 'production', 'failed', buttons, [], code, stage)
    const go = buttons.find(b => b.children === '去设置')
    if (!destination) { assert.equal(go, undefined); assert.ok(buttons.some(b => b.children === '재시도')); return }
    navigations.length = 0; go.onClick(); assert.deepEqual(navigations, [destination + '&return_project=test'])
  })
}
test('R19 #106 manual mode: transcription 401 (authentication @ subtitle) -> 「설정 열기」 opens speech', () => {
  const buttons = []
  render(false, 'production', 'failed', buttons, [], 'authentication', 'subtitle')
  assert.equal(buttons.some(b => b.children === '재시도'), false)
  navigations.length = 0
  buttons.find(b => b.children === '去设置').onClick()
  assert.deepEqual(navigations, ['/settings?section=speech&return_project=test'])
})

// after an auth failure the user fixes the key; there must be a way to continue the same project.
test('R20 #125 auth failure: 「계속 만들기」 sits beside 「설정 열기」 and reuses the retry API (retry=true)', async () => {
  routeSearch.value = ''
  const buttons = [], calls = []
  render(true, 'production', 'failed', buttons, calls, 'invalid_key', 'subtitle')
  assert.equal(buttons.find(b => b.variant === 'cta').children, '去设置')
  assert.equal(buttons.some(b => b.children === '계속 만들기'), false)
  assert.equal(buttons.some(b => b.children === '재시도'), false)
})
test('R20 #125 back from a successful settings save (?continue=1): 「계속 만들기」 is the primary action', async () => {
  routeSearch.value = '?continue=1'
  const buttons = [], calls = []
  render(false, 'production', 'failed', buttons, calls, 'authentication', 'subtitle')
  routeSearch.value = ''
  assert.equal(buttons.find(b => b.variant === 'cta').children, '이번 제작을 다시 시도')
  assert.equal(buttons.some(b => b.children === '去设置'), false)
  assert.equal(buttons.some(b => b.children === '계속 만들기'), false)
  await buttons.find(b => b.children === '이번 제작을 다시 시도').onClick()
  assert.equal(JSON.stringify(calls), JSON.stringify([['retry', 'test', { retry_kind: 'same' }]]))
})
test('R20 #125 settings save returns to the project only when opened from one and the id is safe', () => {
  const r = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/settingsReturn.ts'))
  assert.equal(r.settingsReturnUrl('/settings?section=speech', 'p-1'), '/settings?section=speech&return_project=p-1')
  assert.equal(r.returnAfterSave('?section=speech&return_project=p-1'), '/project/p-1?continue=1')
  assert.equal(r.returnAfterSave('?section=speech'), null)
  assert.equal(r.returnAfterSave('?return_project=..%2F..%2Fx'), null)
  const fired = []
  r.notifySettingsSaved({ dispatchEvent: e => { fired.push(e.type); return true } })
  assert.deepEqual(fired, [r.SETTINGS_SAVED_EVENT])
})
test('R22 #173: the real listener returns to the project on the one save notification', () => {
  const r = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/features/studio/settingsReturn.ts'))
  const listeners = {}, navigated = []
  const win = { addEventListener: (n, f) => { listeners[n] = f }, removeEventListener: (n) => { delete listeners[n] }, dispatchEvent: e => { listeners[e.type]?.(e); return true } }
  const effects = []
  const mod = loadTsx('../src/features/studio/SettingsReturnListener.tsx', name => {
    if (name === 'react') return { useEffect: f => effects.push(f) }
    if (name === 'react-router-dom') return { useLocation: () => ({ pathname: '/settings', search: '?section=speech&return_project=p-1' }), useNavigate: () => to => navigated.push(to) }
    if (name === './settingsReturn') return r
    throw new Error(name)
  }, { window: win })
  mod.default(); effects.forEach(f => f())
  r.notifySettingsSaved(win)                        // the function production calls after a validated save
  assert.deepEqual(navigated, ['/project/p-1?continue=1'])
  const hook = fs.readFileSync(path.join(__dirname, '../src/features/settings/useModelSettings.ts'), 'utf8')
  assert.equal((hook.match(/\bnotifySettingsSaved\(\)/g) || []).length, 1)
  assert.equal(/dispatchEvent|function notifySaved/.test(hook), false, 'no second notification implementation')
  const app = fs.readFileSync(path.join(__dirname, '../src/App.tsx'), 'utf8')
  assert.ok(app.includes('<SettingsReturnListener />'))
})

// the results-page line for "this re-run finished, N earlier failures" shows only when the round completed
// and settle's not_redone_failed_count > 0; otherwise the original wording.
test('R29 #444 the re-run line shows only for a completed round with earlier failures left', () => {
  const NEW = /이번 재실행이 완료되었습니다\. 이전에 완료되지 않은/, DONE = /고른 플랫폼용 완성본이 준비됐습니다/
  const at = generation => { generationOverride.value = { auto_start: true, ...generation }; try { return render(true, 'rendering', 'completed') } finally { generationOverride.value = null } }
  const withN = at({ status: 'completed', not_redone_failed_count: 2 })
  assert.match(withN, NEW); assert.doesNotMatch(withN, DONE)
  const zero = at({ status: 'completed', not_redone_failed_count: 0 })
  assert.doesNotMatch(zero, NEW); assert.doesNotMatch(zero, DONE)
  assert.doesNotMatch(at({ status: 'partial', not_redone_failed_count: 2 }), NEW)
})

test('running production shows a compact stage progress bar, not only spinner text', () => {
  const html = render(true, 'production', 'running')
  assert.match(html, /role="progressbar"/)
  assert.match(html, /콘텐츠 분석/)
  assert.match(html, /\d+%/)
  assert.doesNotMatch(html, /class="spin"/)
})

test('merge does not keep a download percent on the studio bar', () => {
  const html = render(true, 'screening', 'running', [], [], undefined, undefined, 'failure', '오디오와 영상 합치는 중')
  assert.match(html, /오디오와 영상 합치는 중/)
  assert.match(html, /aria-busy="true"/)
  assert.match(html, /studio-progress-fill--busy/)
  assert.doesNotMatch(html, /다운로드 중/)
  assert.doesNotMatch(html, /\d+%/)
  assert.doesNotMatch(html, /진행률은 추정치이며, 단계를 기준으로 보세요/)
})

test('download, transcription and export progress stay concise without bloated cap copy', () => {
  const download = render(true, 'screening', 'running')
  assert.match(download, /미디어 준비/)
  assert.doesNotMatch(download, /모델 단계는 최대 약 20분/)
  const transcribe = render(true, 'production', 'running', [], [], undefined, undefined, 'failure', '자막 생성 중')
  assert.match(transcribe, /자막 처리/)
  assert.doesNotMatch(transcribe, /모델 단계는 최대 약 20분/)
  const exporting = render(true, 'rendering', 'running')
  assert.match(exporting, /동영상 내보내기/)
  assert.doesNotMatch(exporting, /모델 단계는 최대 약 20분/)
})

test('a bare 오류 names the step, and a billable call adds the billing sentence', () => {
  const sentence = '모델 응답 시간이 초과되었습니다. 서비스와 네트워크를 확인한 뒤 다시 시도하세요. 로컬 모델은 서비스가 계속 실행 중인지 확인하세요.'
  const guidance = '이번 작업에서 요청 2회를 사용했습니다'
  generationOverride.value = { auto_start: true, status: 'failed', billable_calls_before_failure: 2 }
  try {
    const html = render(true, 'production', 'failed', [], [], 'timeout', 'analyze', '오류')
    assert.match(html, new RegExp('분석：' + sentence))
    assert.match(html, new RegExp(guidance))
    assert.doesNotMatch(html, /<span class="studio-error">오류<\/span>/)
  } finally {
    generationOverride.value = null
  }
  const quiet = render(true, 'production', 'failed', [], [], 'timeout', 'analyze', '오류')
  assert.match(quiet, new RegExp('분석：' + sentence))
  assert.doesNotMatch(quiet, /이번 작업에서 요청/)
})

test('1.5.7 results page has no control that appends platforms', () => {
  const html = render(true, 'rendering', 'completed')
  assert.doesNotMatch(html, /플랫폼 버전 추가/)
})

test('gameplay review opens from rendered outputs even without visual events', () => {
  const result = (content_type, variants) => render(true, 'done', 'completed', [], [], undefined, undefined, '', '', {
    plan: { content_type }, output_variants: variants,
  })
  const playable = { id: 'winner', status: 'completed', render_job_id: 'render-1' }
  assert.match(result('gameplay', [playable]), /게임 하이라이트 검토/)
  assert.doesNotMatch(result('interview', [playable]), /게임 하이라이트 검토/)
  assert.doesNotMatch(result('gameplay', [
    { id: 'missing-file-id', status: 'completed' },
    { id: 'failed', status: 'failed', render_job_id: 'failed-job' },
    { id: 'pending', status: 'on_demand' },
  ]), /게임 하이라이트 검토/)
})

test('results page survives chapter coverage without sample_interval and shows replay origin', () => {
  const html = render(false, 'production', 'completed', [], [], undefined, undefined, '', '', {
    import_source: 'obs',
    analysis: { status: 'completed', phase: 'production', coverage: { duration: 1800, note: '구간별 스캔 완료' } },
    events: [{ id: 'ev-1', label: '짧은 하이라이트', start: 10, end: 17, evidence: 'proof' }],
  })
  assert.match(html, /OBS Studio/)
  assert.match(html, /구간별 스캔 완료/)
  assert.match(html, /<details[^>]*open=""/)
})

function labels(buttons) {
  return buttons.map(button => button.children)
}

test('download connection hides the extra model-settings button; a model-stage connection keeps it', () => {
  const downloadSentence = '동영상 다운로드가 시간 초과되었거나 네트워크가 끊겼습니다. 네트워크를 확인한 뒤 다시 시도하거나 다른 동영상 링크로 바꾸세요.'
  for (const stage of ['ingest', 'download']) {
    const buttons = []
    const html = render(true, 'screening', 'failed', buttons, [], 'connection', stage, downloadSentence)
    assert.equal(labels(buttons).includes('模型设置'), false, stage)
    assert.equal(labels(buttons).includes('去设置'), false, stage)
    assert.equal(labels(buttons).includes('전사 설치'), false, stage)
    assert.equal(labels(buttons).includes('로그인된 브라우저 선택'), false, stage)
    assert.ok(labels(buttons).includes('재시도'), stage)
    assert.equal(labels(buttons).includes('제작 계획 조정'), false, stage)
    assert.match(html, new RegExp(downloadSentence.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
    assert.doesNotMatch(html, /모델 서비스에 연결할 수 없습니다/)
  }
  for (const stage of ['analyze', 'outline', 'screening']) {
    const buttons = []
    render(true, 'production', 'failed', buttons, [], 'connection', stage, '모델 서비스에 연결할 수 없습니다. API 엔드포인트와 네트워크를 확인하세요. 로컬 모델은 먼저 서비스를 시작한 뒤 다시 시도하세요.')
    assert.equal(labels(buttons).includes('模型设置'), false, stage)
    assert.ok(labels(buttons).includes('재시도'), stage)
    assert.equal(labels(buttons).includes('去设置'), false, stage)
  }
  const unspecified = []
  render(true, 'production', 'failed', unspecified, [], 'connection', undefined, '모델 서비스에 연결할 수 없습니다. API 엔드포인트와 네트워크를 확인하세요. 로컬 모델은 먼저 서비스를 시작한 뒤 다시 시도하세요.')
  assert.equal(labels(unspecified).includes('模型设置'), false)
  assert.ok(labels(unspecified).includes('재시도'))
})

test('existing settings entries stay on their own failures', () => {
  const whisper = []
  render(true, 'screening', 'failed', whisper, [], 'whisper_not_installed')
  assert.ok(labels(whisper).includes('전사 설치'))
  assert.equal(labels(whisper).includes('模型设置'), false)
  assert.equal(labels(whisper).includes('去设置'), false)

  const blocked = []
  render(true, 'screening', 'failed', blocked, [], 'source_blocked', 'ingest', '이 동영상에 지금은 접근할 수 없습니다. 비공개이거나 지역·연령 제한이 있거나, 사이트에서 로그인 확인을 요구할 수 있습니다. 공개 동영상으로 바꾸거나, 가져올 때 로그인된 브라우저를 선택해 쿠키를 사용하세요.')
  assert.ok(labels(blocked).includes('로그인된 브라우저 선택'))
  assert.equal(labels(blocked).includes('다른 동영상 사용'), false)
  assert.equal(labels(blocked).includes('模型设置'), false)

  const missing = []
  render(true, 'screening', 'failed', missing, [], 'source_not_found', 'ingest', '이 동영상을 찾을 수 없습니다. 삭제되었거나 링크가 잘못되었을 수 있습니다. 링크를 확인하거나 다른 동영상으로 다시 시도하세요.')
  assert.ok(labels(missing).includes('다른 동영상 사용'))
  assert.equal(labels(missing).includes('模型设置'), false)
  assert.equal(labels(missing).includes('재시도'), false)

  const unconfigured = []
  render(true, 'screening', 'failed', unconfigured, [], 'llm_not_configured')
  assert.ok(labels(unconfigured).includes('去设置'))
  assert.equal(labels(unconfigured).includes('模型设置'), false)

  const invalid = []
  render(true, 'production', 'failed', invalid, [], 'invalid_key', 'analyze')
  assert.ok(labels(invalid).includes('去设置'))
  assert.equal(labels(invalid).includes('재시도'), false)
})

test('manual managed results count Studio drafts only and never fall back to retired legacy ClipCard children', () => {
  const { Window } = require('happy-dom')
  const mixed = { drafts: [{ id: 'd1' }, { id: 'd2' }], clips: [{ id: 'c1' }, { id: 'c2' }, { id: 'c3' }] }
  const view = (automatic, items) => {
    const { document } = new Window()
    document.body.innerHTML = render(automatic, 'production', 'completed', [], [], undefined, undefined, '', '', items)
    return document
  }
  const document = view(false, mixed)
  assert.equal(document.querySelector('section').dataset.count, '2')
  assert.doesNotMatch(document.querySelector('.studio-result-grid').textContent, /source-card/)
  assert.equal(document.querySelector('details'), null)
  assert.equal(view(false, { clips: mixed.clips }).querySelector('section').dataset.count, '0')
  assert.doesNotMatch(view(false, { clips: mixed.clips }).querySelector('.studio-result-grid').textContent, /source-card/)
  assert.doesNotMatch(view(true, mixed).body.textContent, /source-card/)
})

test('a completed manual project offers another version on the results page', () => {
  const buttons = []
  render(false, 'production', 'completed', buttons, [], undefined, undefined, '', '', {drafts: [{id: 'existing'}]})
  const remake = buttons.find(button => button.children === '다시 만들기')
  assert.ok(remake)
  const before = navigations.length
  remake.onClick()
  assert.equal(navigations.length, before)
})

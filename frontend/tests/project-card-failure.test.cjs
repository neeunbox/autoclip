const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { runInSandbox } = require('./vm-sandbox.cjs')
const ts = require('typescript')
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')

function renderCard(status, error, progressMessage, extra = {}, navigate = () => {}, props = {}) {
  const opened = []
  const stubs = {
    '../i18n': { t: (key, values) => values ? String(key).replace(/\{\{\s*(\w+)\s*\}\}/g, (_, name) => values[name] == null ? '' : String(values[name])) : key },
    'react-i18next': { useTranslation: () => ({}) },
    'react-router-dom': { useNavigate: () => navigate },
    '../services/api': { projectApi: {} },
    '../features/studio/api': { studioApi: { retry: extra.studioRetry || (async () => ({})) } },
    '../utils/externalLinks': { openExternalLink: (url) => { opened.push(url); if (extra.onExternal) extra.onExternal(url) } },
    '../analytics/flags': { useFlag: () => true },
    './UnifiedStatusBar': { UnifiedStatusBar: () => null },
    './FeedbackDialog': { __esModule: true, default: () => null },
    '../features/diagnostics/DiagnosticsDialog': { __esModule: true, default: () => null },
    '../features/studio/DiagnosePanel': { __esModule: true, default: () => null },
    '../features/studio/SwitchModelDialog': { __esModule: true, default: () => null },
    '../stores/useSimpleProgressStore': {
      useSimpleProgressStore: (select) => select({ getProgress: () => ({ message: progressMessage }) }),
    },
    '../ui': { Btn: ({ children, onClick, variant }) => { if (extra.onButton) extra.onButton(children, onClick, variant); return React.createElement('button', {}, children) }, Dialog: () => null, StatusDot: ({ label }) => React.createElement('span', {}, label), Icon: { Play: () => null, Refresh: () => null, Trash: () => null } },
  }
  function load(file) {
    const module = { exports: {} }
    const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React, esModuleInterop: true },
    }).outputText
    runInSandbox(code, {
      module, exports: module.exports, console: { log() {} },
      require: (id) => {
        if (id in stubs) return stubs[id]
        if (id === '@event-catalog' || id === '@failure-messages' || id === '@provider-presets' || id === '@provider-quality') {
          const file = id === '@event-catalog' ? '../../backend/core/event_catalog.json'
            : id === '@failure-messages' ? '../../backend/core/failure_messages.json'
            : id === '@provider-presets' ? '../../backend/presets/provider_presets.json'
            : '../../backend/presets/provider_quality.json'
          const data = JSON.parse(fs.readFileSync(path.join(__dirname, file), 'utf8'))
          return { default: data, __esModule: true }
        }
        if (id.startsWith('.')) {
          const base = path.resolve(path.dirname(file), id)
          const candidate = [base, `${base}.ts`, `${base}.tsx`, `${base}.js`].find(p => fs.existsSync(p))
          if (!candidate) throw new Error('cannot resolve ' + id + ' from ' + file)
          return load(candidate)
        }
        return require(id)
      },
    })
    return module.exports
  }
  const Card = load(path.join(__dirname, '../src/components/ProjectCard.tsx')).default
  if (extra) extra.opened = opened
  return renderToStaticMarkup(React.createElement(Card, {
    project: { id: 'test', name: 'Example', status, error_message: error, created_at: '2026-09-30', ...(extra.project || {}) },
    onDelete() {},
    ...props,
  }))
}

const WEAK = '현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다.'

test('pending plan opens Studio results for managed projects and import review for older projects', () => {
  for (const [settings, expected] of [
    [{ awaiting_confirmation: true, smart_import: { auto_start: false }, import_staging: false }, '/project/test'],
    [{ awaiting_confirmation: true }, '/import/test'],
  ]) {
    const buttons = {}
    const visited = []
    renderCard('pending', null, null, {
      project: { settings }, onButton: (label, click) => { buttons[label] = click },
    }, url => visited.push(url))
    buttons['제안 보기']()
    assert.deepEqual(visited, [expected])
  }
})

test('#428 home card with a replacement stays on the card and offers switch-and-retry', () => {
  const visited = []
  const buttons = {}
  const switched = []
  const html = renderCard('failed', WEAK, null, {
    project: { error_code: 'invalid_response', name: '마 사장 인터뷰' },
    onButton: (label, onClick) => { buttons[label] = onClick },
  }, to => visited.push(to), { replacement: { displayName: 'DeepSeek' }, onSwitchAndRetry: id => switched.push(id) })
  assert.match(html, /실패/)
  assert.match(html, /현재 모델이 타임라인을 만들지 못했습니다\./)
  assert.match(html, /.+?\(으\)로 바꿔 다시 시도/)
  assert.match(html, /<strong>DeepSeek<\/strong>/)
  assert.doesNotMatch(html, /82|주제|자막 블록|자동 재시도|자주/)
  assert.equal(html.includes('href="/project/'), false)
  assert.equal(buttons['전환 후 다시 시도'], undefined)
  buttons['去配置模型']()
  assert.deepEqual(switched, [])
  assert.deepEqual(visited, ['/settings?section=analysis'])
})

test('a second click before the first retry settles does not send another attempt', async () => {
  const calls = []
  let release
  const pending = new Promise(resolve => { release = resolve })
  const buttons = {}
  const restart = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../backend/core/failure_messages.json'), 'utf8')).service_restarted
  renderCard('failed', restart, null, {
    project: { error_code: 'service_restarted', settings: { smart_import: { auto_start: true }, studio_generation_status: 'failed' } },
    studioRetry: async (id, body) => { calls.push([id, body]); await pending },
    onButton: (label, onClick) => { buttons[label] = onClick },
  })
  const first = buttons['이번 제작을 다시 시도']()
  const second = buttons['이번 제작을 다시 시도']()
  release()
  await first
  await second
  assert.equal(calls.length, 1)
  assert.equal(calls[0][1].retry_kind, 'same')
})

test('#428 home card without a replacement offers configure, and does not open the project', () => {
  const visited = []
  const buttons = {}
  const html = renderCard('failed', WEAK, null, {
    project: { error_code: 'invalid_response' },
    onButton: (label, onClick) => { buttons[label] = onClick },
  }, to => visited.push(to))
  assert.match(html, /현재 모델이 타임라인을 만들지 못했습니다\./)
  assert.doesNotMatch(html, /82|주제|자막 블록/)
  assert.equal(buttons['전환 후 다시 시도'], undefined)
  buttons['去配置模型']()
  assert.deepEqual(visited, ['/settings?section=analysis'])
  assert.equal(buttons['재시도'], undefined)
})

test('B2 home card: whisper gate codes lead with 전사 설치 and keep retry secondary', () => {
  for (const code of ['whisper_not_installed', 'whisper_install_failed', 'whisper_model_missing', 'whisper_model_failed']) {
    const visited = []
    const buttons = {}
    renderCard('failed', '로컬 받아쓰기가 아직 설치되지 않았습니다', null, {
      project: { error_code: code },
      onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
    }, to => visited.push(to))
    assert.equal(buttons['전사 설치'].variant, 'cta', code)
    assert.equal(buttons['재시도'], undefined, code)
    assert.equal(buttons['전사 설정'], undefined, code)
    buttons['전사 설치'].onClick()
    assert.deepEqual(visited, ['/settings?section=speech'])
  }
  const buttons = {}
  renderCard('failed', '요청 제한 시간', null, {
    project: { error_code: 'timeout' },
    onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
  })
  assert.equal(buttons['전사 설치'], undefined)
  assert.equal(buttons['재시도'].variant, 'cta')
})

test('a generic invalid timeline does not add model settings on the project card', () => {
  const buttons = {}
  const error = '타임라인 모델 응답에 유효한 시간 구간이 없습니다(주제 1개, 자막 블록 1개).  구조화된 타임라인을 안정적으로 반환하는 모델로 바꾼 뒤 다시 시도하세요. 로컬 모델은 현재 자막 길이를 지원해야 합니다. 이 단계는 아직 점수 매기기나 최소 길이 필터에 들어가지 않았습니다.'
  renderCard('failed', error, null, {
    project: { error_code: 'invalid_response' },
    onButton: (label, onClick) => { buttons[label] = onClick },
  })
  assert.equal(buttons['模型设置'], undefined)
})

test('a quota failure is not rewritten into an invalid-key prompt', () => {
  const messages = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../backend/core/failure_messages.json'), 'utf8'))
  const html = renderCard('failed', messages.insufficient_quota, null, {
    project: { error_code: 'llm_auth_invalid', upstream_error_type: 'insufficient_quota' },
  })
  assert.match(html, /사용 한도를 모두 썼습니다\. 잔액을 확인해 주세요\./)
  assert.doesNotMatch(html, /충전하거나 토큰을 교체/)
  assert.doesNotMatch(html, /API 키가 잘못되었/)
})

test('failed project shows the persisted reason even after progress state is lost', () => {
  const html = renderCard('error', 'Whisper 모델 파일이 없거나 불완전합니다.')
  assert.match(html, /role="alert"/)
  assert.match(html, /음성 인식 모델 파일이 없거나 불완전합니다\. 다시 다운로드하세요\./)
})

test('progress failure remains visible before project refresh and is escaped', () => {
  const html = renderCard('failed', null, 'failed <script>alert(1)</script>')
  assert.match(html, /이번엔 끝내지 못했습니다\. 다시 시도할 수 있습니다\./)
  assert.doesNotMatch(html, /failed &lt;script&gt;|<script>/)
})

test('successful retry does not show a stale failure', () => {
  const html = renderCard('completed', 'stale failure', 'old progress')
  assert.doesNotMatch(html, /stale failure|old progress|role="alert"/)
})

test('restart-interrupted automatic project shows its reason and regenerates from the project page (RC156 #13)', async () => {
  const visited = []
  const buttons = {}
  const restart = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../backend/core/failure_messages.json'), 'utf8')).service_restarted
  const html = renderCard('failed', restart, null, {
    project: { error_code: 'service_restarted', settings: { smart_import: { auto_start: true }, studio_generation_status: 'failed' } },
    onButton: (label, onClick) => { buttons[label] = onClick },
  }, (to) => visited.push(to))
  assert.match(html, /role="alert"/)
  assert.match(html, /앱이 다시 시작되어 이번 제작이 중단되었습니다\./)
  assert.equal(html.includes(restart), false)
  assert.match(html, />이번 제작을 다시 시도</)
  assert.equal(buttons['다시 생성'], undefined)
  await buttons['이번 제작을 다시 시도']()
  assert.deepEqual(visited, [])
})

test('failed screening retries on the card without reopening import review', async () => {
  const visited = []
  const buttons = {}
  renderCard('failed', '가져오기 실패', null, {
    project: { settings: { smart_import: { auto_start: false } } },
    onButton: (label, onClick) => { buttons[label] = onClick },
  }, (to) => visited.push(to))
  await buttons['재시도']()
  assert.deepEqual(visited, [])
})


test('X2 home card: whisper gates lead with install_asr CTA 전사 설치', () => {
  for (const code of ['whisper_not_installed', 'whisper_install_failed', 'whisper_model_missing', 'whisper_model_failed']) {
    const visited = []
    const buttons = {}
    renderCard('failed', '로컬 받아쓰기가 아직 설치되지 않았습니다', null, {
      project: { error_code: code },
      onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
    }, to => visited.push(to))
    assert.equal(buttons['전사 설치'].variant, 'cta', code)
    assert.equal(buttons['다른 모델로 다시 시도'], undefined, code)
    buttons['전사 설치'].onClick()
    assert.deepEqual(visited, ['/settings?section=speech'])
  }
})

test('X2 home card: switchable upstream + ≥2 connections offers 다른 모델로 다시 시도', () => {
  const switched = []
  const buttons = {}
  const options = [
    { connectionId: 'c1', model: 'm1', displayName: 'A', providerId: 'api88', success_rate: 0.9 },
    { connectionId: 'c2', model: 'm2', displayName: 'B', providerId: 'infistar', success_rate: 0.8 },
  ]
  renderCard('failed', '요청이 너무 많습니다', null, {
    project: { error_code: 'rate_limited', upstream_error_type: 'rate_limited' },
    onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
  }, () => {}, {
    connectionCount: 2,
    switchOptions: options,
    onSwitchAndRetry: (id, choice) => { switched.push({ id, choice }) },
  })
  assert.equal(buttons['다른 모델로 다시 시도'].variant, 'cta')
  assert.equal(buttons['재시도'], undefined)
  // Without a real dialog stub capturing open, openSwitchDialog sets switchOpen;
  // SwitchModelDialog is stubbed null so confirm path is covered via onSwitchAndRetry with choice in HomePage.
  buttons['다른 모델로 다시 시도'].onClick()
})

test('X2 home card: one connection timeout retries and does not demand another provider', () => {
  const buttons = {}
  const html = renderCard('failed', '상위 서비스 시간 초과', null, {
    project: { error_code: 'timeout', upstream_error_type: 'timeout' },
    onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
  }, () => {}, { connectionCount: 1 })
  assert.equal(buttons['재시도'].variant, 'cta')
  assert.equal(buttons['去设置'], undefined)
  assert.equal(buttons['다른 모델로 다시 시도'], undefined)
  assert.doesNotMatch(html, /다른 서비스 제공업체를 추가하세요/)
})

test('X2/X3 home card: insufficient_quota leads with balance check, not a recharge button wall', () => {
  const buttons = {}
  const html = renderCard('failed', '잔액이 부족합니다', null, {
    project: { error_code: 'provider_error', upstream_error_type: 'insufficient_quota' },
    onButton: (label, onClick, variant) => { buttons[label] = { onClick, variant } },
  }, () => {}, { analysisProvider: 'api88' })
  assert.equal(buttons['잔액 확인 및 연결 테스트'].variant, 'cta')
  assert.equal(buttons['88API 충전하기'], undefined)
  assert.doesNotMatch(html, /API 키가 잘못되었/)
})


test('failed card with empty/bare message still shows step-level human copy (#491 tip soft)', () => {
  const messages = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../backend/core/failure_messages.json'), 'utf8'))
  for (const [error, code] of [[null, 'service_restarted'], ['', 'timeout'], ['오류', 'provider_error'], ['실패', null]]) {
    const html = renderCard('failed', error, null, { project: { error_code: code } })
    assert.match(html, /role="alert"/, String(error))
    assert.doesNotMatch(html, /<p class="ac-failure-reason"><\/p>/, String(error))
    assert.doesNotMatch(html, /<p class="ac-failure-reason">오류<\/p>/, String(error))
    if (code === 'service_restarted') assert.ok(html.includes('앱이 다시 시작되어 이번 제작이 중단되었습니다.'))
    assert.equal(html.includes(messages.service_restarted || '___'), false)
  }
})

test('failed card shows one short reason and keeps the long catalog text off the card', () => {
  const messages = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../backend/core/failure_messages.json'), 'utf8'))
  const html = renderCard('failed', messages.timeout, null, {
    project: { error_code: 'timeout', processing_config: { failure_stage: 'highlight' } },
  })
  assert.match(html, /응답 시간이 초과되었습니다\. 다시 시도할 수 있습니다\./)
  assert.match(html, /더 많은 옵션/)
  assert.doesNotMatch(html, />상세 보기<|>진단 보내기<|>피드백</)
  assert.doesNotMatch(html, /분석：/)
  assert.equal(html.includes(messages.timeout), false)
})


test('failed card keeps one primary action and does not show a billable-call charge line', () => {
  const html = renderCard('failed', '오류', null, {
    project: {
      error_code: 'provider_error',
      processing_config: { billable_calls_before_failure: 3, failure_stage: 'analyze' },
    },
  })
  assert.match(html, /모델 서비스가 인식할 수 없는 오류/)
  assert.doesNotMatch(html, /분석：/)
  assert.doesNotMatch(html, /이번 작업에서 요청/)
  assert.doesNotMatch(html, /ac-project-billing/)
  assert.doesNotMatch(html, /이번에는 쓸 수 있는 결과가 없습니다/)
})

test('duration failure on an older managed card explains the limit and retries in the list', async () => {
  const error = '하이라이트: 타임라인 추출 결과가 비어 있습니다: 유효한 후보 4개가 자막 경계 보정 후 모두 최소 길이(20초)에 미치지 못했습니다. 인접한 구간을 합치고 보충해도 길이가 부족합니다.'
  const visited = [], calls = [], buttons = {}
  const html = renderCard('failed', error, null, {
    project: { error_code: 'timeline_empty', settings: { smart_import: { auto_start: false } } },
    studioRetry: async (id, options) => calls.push([id, options.scope]),
    onButton: (label, action) => { buttons[label] = action },
  }, to => visited.push(to))
  assert.match(html, /후보 구간 4개 모두 20초/)
  assert.match(html, /후보 구간 .+?개 모두 .+?초보다 짧습니다\. 한 주제를 끊김 없이 끝까지 다룬 영상을 사용해 보세요\./)
  await buttons['이번 제작을 다시 시도']()
  assert.deepEqual(visited, [])
  assert.deepEqual(calls, [['test', 'project']])
})

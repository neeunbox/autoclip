const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('path')
const ts = require('typescript')

const root = path.resolve(__dirname, '../..')
const hintSource = fs.readFileSync(path.join(root, 'frontend/src/features/diagnostics/failureHintPolicy.ts'), 'utf8')
const viewSource = fs.readFileSync(path.join(root, 'frontend/src/features/diagnostics/FailureHint.tsx'), 'utf8')
const compiled = ts.transpileModule(hintSource, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText
const hintModule = { exports: {} }
const loadHint = new Function('module', 'exports', 'localStorage', compiled)
loadHint(hintModule, hintModule.exports, { getItem: () => null, setItem: () => undefined })
const hint = hintModule.exports

test('a failed project card keeps the thumbnail above the text', () => {
  const css = fs.readFileSync(path.join(root, 'frontend/src/ui/ac.css'), 'utf8')
  const card = fs.readFileSync(path.join(root, 'frontend/src/components/ProjectCard.tsx'), 'utf8')
  assert.match(css, /\.ac-card \{[^}]*flex-direction: column/)
  assert.match(css, /\.ac-card-thumb \{[^}]*aspect-ratio: 16 \/ 9/)
  assert.doesNotMatch(css, /ac-project-card--failed[\s\S]*112px/)
  assert.match(card, /ac-failure-summary/)
  assert.match(card, /failureView\.primary/)
  assert.match(card, /ac-failure-outcome/)
})

test('the startup card and the import prompt are gone', () => {
  const app = fs.readFileSync(path.join(root, 'frontend/src/App.tsx'), 'utf8')
  const importer = fs.readFileSync(path.join(root, 'frontend/src/features/studio/CreativeImport.tsx'), 'utf8')
  assert.equal(fs.existsSync(path.join(root, 'frontend/src/features/diagnostics/DiagnosticsNotice.tsx')), false)
  assert.doesNotMatch(app, /DiagnosticsNotice/)
  assert.doesNotMatch(importer, /FailureHint|짧은 영상|자동 전송/)
  assert.match(viewSource, /aria-live="polite"/)
  assert.match(viewSource, /FAILURE_HINT_MS/)
  assert.match(viewSource, /FAILURE_HINT_MAX_MS/)
  assert.match(viewSource, /navigate\('\/settings\?section=diagnostics'\)/)
  assert.doesNotMatch(viewSource, /setConsent|aria-modal|ac-dialog-backdrop|autoFocus/)
  assert.doesNotMatch(viewSource, /보냈습니다|전송했습니다/)
})

test('the short hint does not mention media, and an explicit off choice does not claim collection', () => {
  const on = { diagnostics: true, media: true }
  for (const origin of ['file', 'link', 'unknown']) assert.equal(hint.hintKind(origin, on), 'on')
  assert.equal(hint.hintKind('file', { diagnostics: true, media: false }), 'on')
  assert.equal(hint.hintKind('file', { diagnostics: false, media: true }), 'off')
  assert.equal(hint.hintKind('link', { diagnostics: false, media: false }), 'off')
  assert.equal(hint.hintKind('file', { diagnostics: true, media: true, unreadable: true }), 'off')
  assert.equal(hint.HINT_COPY.on, '이번 오류 정보를 모아 경험을 개선합니다. 설정에서 끌 수 있습니다.')
  assert.doesNotMatch(hint.HINT_COPY.on, /영상|클립|원본|보냈습니다|성공/)
  assert.match(hint.HINT_COPY.off, /이번에는 자동으로 보내지 않습니다\. 설정에서 켤 수 있습니다\./)
  assert.doesNotMatch(hint.HINT_COPY.off, /모아|영상/)
})

test('the first failure is remembered across a restart and does not repeat', () => {
  const memory = new Map()
  const storage = {
    getItem: key => memory.has(key) ? memory.get(key) : null,
    setItem: (key, value) => memory.set(key, value),
  }
  const first = hint.createHintGate(storage)
  assert.equal(first.claim(), true)
  assert.equal(first.claim(), false)
  const restarted = hint.createHintGate(storage)
  assert.equal(restarted.claim(), false)
  assert.equal(memory.get(hint.FAILURE_HINT_KEY), '1')
})

test('a failure already on screen is history; only a live flip arms the hint', () => {
  const home = fs.readFileSync(path.join(root, 'frontend/src/pages/HomePage.tsx'), 'utf8')
  const detail = fs.readFileSync(path.join(root, 'frontend/src/pages/ProjectDetailPage.tsx'), 'utf8')
  const importer = fs.readFileSync(path.join(root, 'frontend/src/features/studio/CreativeImport.tsx'), 'utf8')
  assert.match(home, /nextLiveFailure/)
  assert.match(home, /<FailureHint/)
  assert.match(detail, /nextLiveFailure/)
  assert.doesNotMatch(importer, /FailureHint/)
  assert.match(importer, /navigate\(`\/project\/\$\{result\.project_id\}`\)/)
  let previous = {}
  let step = hint.nextLiveFailure(previous, [{ id: 'old', status: 'failed', source_file: 'a.mp4' }])
  assert.equal(step.failed, null)
  previous = step.previous
  step = hint.nextLiveFailure(previous, [{ id: 'old', status: 'failed', source_file: 'a.mp4' }])
  assert.equal(step.failed, null)
  step = hint.nextLiveFailure({}, [{ id: 'live', status: 'processing', source_file: 'b.mp4' }])
  step = hint.nextLiveFailure(step.previous, [{ id: 'live', status: 'failed', source_file: 'b.mp4' }])
  assert.equal(step.failed.id, 'live')
})

test('the hint dismisses itself and pauses while hovered', () => {
  const pending = []
  const schedule = (fn, ms) => { const id = pending.length; pending.push({ fn, ms, id }); return id }
  const cancel = id => { const item = pending.find(entry => entry.id === id); if (item) item.cancelled = true }
  let done = 0
  const clock = hint.createHintTimer(hint.FAILURE_HINT_MS, () => { done += 1 }, schedule, cancel)
  clock.start(1_000)
  assert.equal(pending[0].ms, 7000)
  clock.pause(3_000)
  assert.equal(clock.paused, true)
  assert.equal(clock.remaining, 5000)
  clock.resume(4_000)
  assert.equal(pending.at(-1).ms, 5000)
  pending.at(-1).fn()
  assert.equal(done, 1)
  clock.resume(9_000)
  assert.equal(done, 1)
})

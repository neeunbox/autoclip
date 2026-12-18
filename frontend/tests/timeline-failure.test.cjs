const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { runInSandbox } = require('./vm-sandbox.cjs')
const ts = require('typescript')

function load(relativePath) {
  const file = path.join(__dirname, relativePath)
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText
  const module = { exports: {} }
  runInSandbox(code, { module, exports: module.exports })
  return module.exports
}

const { classifyTimelineEmpty, weakLocalTimelineFailure } = load('../src/utils/timelineFailure.ts')
const { classifyLlmKeyFailure } = require('./load-ts.cjs').loadTs(path.join(__dirname, '../src/utils/llmFailure.ts'))
const { classifySubtitleFailure } = load('../src/utils/subtitleFailure.ts')

// backend empty_timeline_failure().user_message()와 같다. CLI가 이 문장을 last_error에 쓴다.
const LAST_ERROR = '타임라인 추출 결과가 비어 있습니다: 4개 주제가 정렬과 길이 필터를 거친 뒤 쓸 수 있는 구간이 남지 않았습니다. 짧은 영상의 구간은 최소 길이 필터에 자주 걸리거나(짧은 영상은 약 10초부터), 모델이 준 타임스탬프가 자막과 맞지 않습니다. 더 길고 말이 이어지는 소재로 바꿔 다시 시도하세요.'
const PROGRESS = `처리 실패: ${LAST_ERROR}`

test('classifies the stable code and a last_error that has no code', () => {
  assert.equal(classifyTimelineEmpty('anything', 'timeline_empty'), true)
  assert.equal(classifyTimelineEmpty(LAST_ERROR), true)
  assert.equal(classifyTimelineEmpty(PROGRESS), true)
  assert.equal(classifyTimelineEmpty('타임라인이 비어 있습니다: 쓸 수 있는 구간이 없습니다.'), true)
})

test('does not treat model, scoring, or subtitle failures as an empty timeline', () => {
  assert.equal(classifyTimelineEmpty('사용할 수 있는 LLM 제공업체가 없습니다(현재 선택: 알리바바 통의천문 · qwen-plus). API Key 또는 로컬 서비스 주소가 없습니다. 직접 마련한 API Key가 필요합니다(로컬 Ollama / LM Studio는 먼저 서비스를 시작하세요). 「설정 → 서비스 제공자 및 모델」에서 제공업체, 키, 모델 이름을 입력하고 「연결 테스트」 후 다시 시도하세요.'), false)
  assert.equal(classifyTimelineEmpty('점수 필터를 통과한 구간이 없습니다(후보 4개, 임계값 0.7). 「설정 → 서비스 제공자 및 모델 → 최소 점수」를 낮춘 뒤 다시 시도하거나 더 강한 모델로 바꾸세요.'), false)
  assert.equal(classifyTimelineEmpty('분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.'), false)
  assert.equal(classifyTimelineEmpty(''), false)
  assert.equal(classifyTimelineEmpty(null, 'llm_not_configured'), false)
  assert.equal(classifyTimelineEmpty(null, 'whisper_not_installed'), false)
})

test('an empty timeline last_error does not open model or transcription settings', () => {
  assert.equal(classifyLlmKeyFailure(LAST_ERROR), false)
  assert.equal(classifyLlmKeyFailure(LAST_ERROR, 'timeline_empty'), false)
  assert.equal(classifyLlmKeyFailure(PROGRESS), false)
  assert.equal(classifySubtitleFailure(LAST_ERROR), null)
  assert.equal(classifySubtitleFailure(LAST_ERROR, 'timeline_empty'), null)
  assert.equal(classifySubtitleFailure(PROGRESS), null)
  assert.equal(LAST_ERROR.includes('설정 → 서비스 제공자 및 모델'), false)
  assert.equal(LAST_ERROR.includes('API Key'), false)
  assert.equal(LAST_ERROR.includes('연결 테스트'), false)
})

const WEAK = '현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다.'
const WEAK_PROGRESS = `처리 실패: ${WEAK}`
const GENERIC = '타임라인 모델 응답에 유효한 시간 구간이 없습니다(주제 82개, 자막 블록 14개).  구조화된 타임라인을 안정적으로 반환하는 모델로 바꾼 뒤 다시 시도하세요. 로컬 모델은 현재 자막 길이를 지원해야 합니다. 이 단계는 아직 점수 매기기나 최소 길이 필터에 들어가지 않았습니다.'

test('#428 weak-local empty intervals are not an empty timeline and keep the short sentence', () => {
  assert.equal(weakLocalTimelineFailure(WEAK, 'invalid_response'), true)
  assert.equal(weakLocalTimelineFailure(WEAK_PROGRESS, 'invalid_response'), true)
  assert.equal(weakLocalTimelineFailure(WEAK), true)
  assert.equal(weakLocalTimelineFailure(GENERIC, 'invalid_response'), false)
  assert.equal(weakLocalTimelineFailure(WEAK, 'timeline_empty'), false)
  assert.equal(classifyTimelineEmpty(WEAK, 'invalid_response'), false)
  assert.equal(classifyLlmKeyFailure(WEAK, 'invalid_response'), false)
  const backend = fs.readFileSync(path.join(__dirname, '../../backend/core/weak_local_timeline.py'), 'utf8')
  assert.match(backend, /현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다./)
  assert.doesNotMatch(backend, /자동 재시도를 모두 사용/)
  const detail = fs.readFileSync(path.join(__dirname, '../src/pages/ProjectDetailPage.tsx'), 'utf8')
  const card = fs.readFileSync(path.join(__dirname, '../src/components/ProjectCard.tsx'), 'utf8')
  const presentation = fs.readFileSync(path.join(__dirname, '../src/features/studio/failurePresentation.ts'), 'utf8')
  assert.doesNotMatch(detail, /weakLocalTimelineFailure/)
  assert.match(presentation, /去配置模型/)
  assert.match(card, /전환 후 다시 시도/)
})

test('failure screens do not route an empty timeline to Settings → Model', () => {
  const detail = fs.readFileSync(path.join(__dirname, '../src/pages/ProjectDetailPage.tsx'), 'utf8')
  const card = fs.readFileSync(path.join(__dirname, '../src/components/ProjectCard.tsx'), 'utf8')
  assert.match(detail, /classifyTimelineEmpty/)
  assert.match(detail, /!timelineEmpty && classifyLlmKeyFailure/)
  assert.match(card, /presentFailure/)
  assert.doesNotMatch(card, /section=model/)
})

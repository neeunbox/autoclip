const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { loadTs } = require('./load-ts.cjs')

function loadClassifier() {
  return loadTs(path.join(__dirname, '../src/utils/llmFailure.ts'))
}

const { classifyLlmKeyFailure } = loadClassifier()

const LEGACY = '사용할 수 있는 LLM 제공업체가 없습니다(현재 선택: 알리바바 통의천문 · qwen-plus). API Key 또는 로컬 서비스 주소가 없습니다. 직접 마련한 API Key가 필요합니다(로컬 Ollama / LM Studio는 먼저 서비스를 시작하세요). 「설정 → 서비스 제공자 및 모델」에서 제공업체, 키, 모델 이름을 입력하고 「연결 테스트」 후 다시 시도하세요.'

test('invalid credentials use distinct localized copy even with a stale missing-key message', () => {
  const { llmFailureText } = loadClassifier()
  assert.equal(classifyLlmKeyFailure(LEGACY, 'llm_auth_invalid'), false)
  const key = llmFailureText(LEGACY, 'llm_auth_invalid')
  assert.equal(key, 'API 키가 잘못되었거나 만료되었습니다. 설정에서 업데이트한 뒤 다시 시도하세요.')
  for (const locale of ['zh', 'zh-TW', 'en', 'ja', 'ko', 'es', 'pt', 'ru', 'fr', 'id', 'tr', 'vi', 'de', 'it', 'pl', 'th', 'nl', 'uk', 'hi', 'ar']) {
    const catalog = JSON.parse(fs.readFileSync(path.join(__dirname, `../src/i18n/locales/${locale}.json`), 'utf8'))
    assert.ok(catalog[key], locale)
    if (locale !== 'ko') assert.notEqual(catalog[key], key)
  }
  assert.equal(llmFailureText(LEGACY, 'llm_not_configured'), LEGACY)
})

test('insufficient_quota is recharge copy, even when the coarse code says the key is invalid', () => {
  const { llmFailureText } = loadClassifier()
  const { USER_MESSAGES } = loadTs(path.join(__dirname, '../src/analytics/failureCodes.ts'))
  const quota = USER_MESSAGES.insufficient_quota
  const key = USER_MESSAGES.llm_auth_invalid
  assert.match(quota, /충전하거나 토큰을 교체/)
  assert.equal(llmFailureText(key, 'llm_auth_invalid', 'insufficient_quota'), quota)
  assert.equal(llmFailureText(quota, 'llm_auth_invalid'), quota)
  assert.equal(llmFailureText(USER_MESSAGES.provider_error, 'provider_error', 'insufficient_quota'), quota)
  assert.equal(llmFailureText(LEGACY, 'llm_auth_invalid', 'invalid_key'), key)
})

test('503 coarse provider_error shows the upstream_unavailable sentence', () => {
  const { llmFailureText } = loadClassifier()
  const { USER_MESSAGES } = loadTs(path.join(__dirname, '../src/analytics/failureCodes.ts'))
  const generic = USER_MESSAGES.provider_error
  assert.match(generic, /인식할 수 없는 오류/)
  assert.equal(llmFailureText(generic, 'provider_error', 'upstream_unavailable'), USER_MESSAGES.upstream_unavailable)
  assert.equal(llmFailureText('', 'provider_error', 'upstream_unavailable'), USER_MESSAGES.upstream_unavailable)
  assert.equal(llmFailureText('모델 서비스를 일시적으로 사용할 수 없습니다. 잠시 후 다시 시도하세요.', 'provider_error', 'upstream_unavailable'), '모델 서비스를 일시적으로 사용할 수 없습니다. 잠시 후 다시 시도하세요.')
  assert.equal(llmFailureText(generic, 'provider_error', 'unknown'), generic)
  assert.equal(llmFailureText('Error code: 401 sk-secret', 'unexpected'), 'Error code: 401 sk-secret')
})

test('classifies a missing key, a failed provider test, and the stable code', () => {
  assert.equal(classifyLlmKeyFailure('anything', 'llm_not_configured'), true)
  assert.equal(classifyLlmKeyFailure(LEGACY), true)
  assert.equal(classifyLlmKeyFailure('LLM 제공업체가 설정되지 않았습니다. API 키를 준비해 「설정 → 서비스 제공자 및 모델」에 입력하세요'), true)
  assert.equal(classifyLlmKeyFailure('연결 테스트에 실패했습니다. 「설정 → 서비스 제공자 및 모델」에서 직접 마련한 키와 모델 이름을 확인한 뒤 다시 시도해 주세요.'), true)
  assert.equal(classifyLlmKeyFailure('API 연결 테스트에 실패했습니다: API Key를 확인하세요'), true)
})

test('does not treat scoring, subtitle, or empty-timeline failures as a missing model key', () => {
  assert.equal(classifyLlmKeyFailure('점수 필터를 통과한 구간이 없습니다(후보 4개, 임계값 0.7). 「설정 → 서비스 제공자 및 모델 → 최소 점수」를 낮춘 뒤 다시 시도하거나 더 강한 모델로 바꾸세요.'), false)
  assert.equal(classifyLlmKeyFailure('분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.'), false)
  const timeline = '타임라인 추출 결과가 비어 있습니다: 4개 주제가 정렬과 길이 필터를 거친 뒤 쓸 수 있는 구간이 남지 않았습니다. 짧은 영상의 구간은 최소 길이 필터에 자주 걸리거나(짧은 영상은 약 10초부터), 모델이 준 타임스탬프가 자막과 맞지 않습니다. 더 길고 말이 이어지는 소재로 바꿔 다시 시도하세요.'
  assert.equal(classifyLlmKeyFailure(timeline), false)
  assert.equal(classifyLlmKeyFailure(timeline, 'timeline_empty'), false)
  assert.equal(classifyLlmKeyFailure('처리 실패: ' + timeline), false)
  assert.equal(classifyLlmKeyFailure(''), false)
  assert.equal(classifyLlmKeyFailure(null, 'whisper_not_installed'), false)
  assert.equal(classifyLlmKeyFailure(null, 'timeline_empty'), false)
})

test('failure screens deep-link to Settings → Model', () => {
  const detail = fs.readFileSync(path.join(__dirname, '../src/pages/ProjectDetailPage.tsx'), 'utf8')
  const card = fs.readFileSync(path.join(__dirname, '../src/components/ProjectCard.tsx'), 'utf8')
  const empty = fs.readFileSync(path.join(__dirname, '../src/components/LlmKeyFailureEmpty.tsx'), 'utf8')
  const en = JSON.parse(fs.readFileSync(path.join(__dirname, '../src/i18n/locales/en.json'), 'utf8'))
  assert.match(detail, /\/settings\?section=model/)
  assert.match(card, /\/settings\?section=analysis/)
  assert.match(empty, /모델 설정 열기/)
  assert.match(en['API 키는 직접 준비해야 합니다. 설정 → 서비스 제공자 및 모델에서 제공자, 키, 모델 이름을 입력한 뒤 연결 테스트를 실행하세요. 키는 해당 제공자 콘솔에서 발급하며 이 기기에만 저장됩니다.'], /Settings → Providers and models/)
  assert.match(en['API 키는 직접 준비해야 합니다. 설정 → 서비스 제공자 및 모델에서 제공자, 키, 모델 이름을 입력한 뒤 연결 테스트를 실행하세요. 키는 해당 제공자 콘솔에서 발급하며 이 기기에만 저장됩니다.'], /Bring your own API key/)
})

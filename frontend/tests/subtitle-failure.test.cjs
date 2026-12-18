const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { runInSandbox } = require('./vm-sandbox.cjs')
const ts = require('typescript')

function loadClassifier() {
  const file = path.join(__dirname, '../src/utils/subtitleFailure.ts')
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText
  const module = { exports: {} }
  runInSandbox(code, { module, exports: module.exports })
  return module.exports
}

const { classifySubtitleFailure } = loadClassifier()

const LEGACY = '분석할 자막이 없습니다: 영상에 자막이 없고 로컬 전사가 결과를 생성하지 못했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper 모델을 설치해 AutoClip이 자동으로 받아쓰게 하거나, .srt 자막을 가져온 뒤 다시 시도하세요.'

test('classifies structured codes and the four user-facing cases', () => {
  assert.equal(classifySubtitleFailure('anything', 'whisper_not_installed'), 'whisper_not_installed')
  assert.equal(classifySubtitleFailure('anything', 'whisper_install_failed'), 'whisper_install_failed')
  assert.equal(classifySubtitleFailure('anything', 'transcription_empty'), 'transcription_empty')
  assert.equal(classifySubtitleFailure('그래픽 카드 실패', 'subtitle_setup'), 'subtitle_setup')
  assert.equal(classifySubtitleFailure(LEGACY), 'subtitle_unknown')
  assert.equal(
    classifySubtitleFailure('분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.'),
    'whisper_not_installed',
  )
  assert.equal(
    classifySubtitleFailure('분석할 자막이 없습니다: 영상에 자막이 없고 Whisper의 지난 설치가 성공하지 못했습니다.'),
    'whisper_install_failed',
  )
  assert.equal(
    classifySubtitleFailure('분석할 자막이 없습니다: 영상에 자막이 없고 Whisper는 설치되어 있지만 이번 전사에서 쓸 수 있는 자막이 생성되지 않았습니다.'),
    'transcription_empty',
  )
  assert.equal(classifySubtitleFailure('자막 파일이 존재하지 않습니다'), 'subtitle_unknown')
})

test('does not treat unrelated failures as a transcription settings problem', () => {
  assert.equal(classifySubtitleFailure('사용할 수 있는 LLM 제공업체가 없습니다(현재 선택: 알리바바 통의천문 · qwen-plus). API Key 또는 로컬 서비스 주소가 없습니다. 직접 마련한 API Key가 필요합니다(로컬 Ollama / LM Studio는 먼저 서비스를 시작하세요). 「설정 → 서비스 제공자 및 모델」에서 제공업체, 키, 모델 이름을 입력하고 「연결 테스트」 후 다시 시도하세요.'), null)
  assert.equal(classifySubtitleFailure('점수 필터를 통과한 구간이 없습니다(후보 4개, 임계값 0.7). 「설정 → 서비스 제공자 및 모델 → 최소 점수」를 낮춘 뒤 다시 시도하거나 더 강한 모델로 바꾸세요.'), null)
  const timeline = '타임라인 추출 결과가 비어 있습니다: 4개 주제가 정렬과 길이 필터를 거친 뒤 쓸 수 있는 구간이 남지 않았습니다. 짧은 영상의 구간은 최소 길이 필터에 자주 걸리거나(짧은 영상은 약 10초부터), 모델이 준 타임스탬프가 자막과 맞지 않습니다. 더 길고 말이 이어지는 소재로 바꿔 다시 시도하세요.'
  assert.equal(classifySubtitleFailure(timeline), null)
  assert.equal(classifySubtitleFailure(timeline, 'timeline_empty'), null)
  assert.equal(classifySubtitleFailure(''), null)
  assert.equal(classifySubtitleFailure(null, 'not_a_code'), null)
})


test('safe cloud ASR failures keep the generic failure view and never request Whisper installation', () => {
  const hint = '「설정 → 기본 모델 → 음성을 자막으로」에서 선택한 클라우드 전사의 서비스, 키, 모델을 확인하고, 서비스가 정상이면 다시 시도하거나 .srt 자막을 가져오세요.'
  const messages = [
    '클라우드 전사 요청 실패(HTTP 409). 키, 사용 한도, 모델 권한을 확인해 주세요.',
    '클라우드 전사 연결에 실패했거나 응답 형식이 올바르지 않습니다. 잠시 뒤 다시 시도해 주세요.',
    '전사 결과가 비어 있습니다. 오디오에 인식 가능한 음성이 없을 수 있습니다.',
    '이번에는 쓸 수 있는 전사 결과를 얻지 못했습니다.',
  ]
  for (const message of messages) {
    assert.equal(classifySubtitleFailure(`클라우드 전사 실패: ${message} ${hint}`, 'provider_error'), null)
  }
})

test('source_too_short / source_no_audio never open transcription settings (RC156 #10 #11)', () => {
  const noAudio = '이 영상에는 소리가 없어 자막을 만들 수 없습니다. SRT 자막을 첨부해 다시 가져오세요. 화면으로 편집하려면 ‘설정 → 제공자와 모델’에서 이미지를 볼 수 있는 모델로 바꾸세요.'
  assert.equal(classifySubtitleFailure(noAudio, 'source_no_audio'), null)
  assert.equal(classifySubtitleFailure('영상이 너무 짧습니다. 10초 미만이라 자막으로 완결된 클립을 만들 수 없습니다. 10초 이상인 영상을 사용해 주세요.', 'source_too_short'), null)
  // Even text mentioning transcription settings stays out when the code says it is the source.
  assert.equal(classifySubtitleFailure('자막 설정 → 기본 모델 → 음성을 자막으로', 'source_no_audio'), null)
})

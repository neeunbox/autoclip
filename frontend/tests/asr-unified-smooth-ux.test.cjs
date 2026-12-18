const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const React = require('react')
const { loadTs } = require('./load-ts.cjs')

const ROOT = path.resolve(__dirname, '..')
const LOCALES_DIR = path.join(ROOT, 'src/i18n/locales')
const EXPECTED_LANGS = [
  'ar', 'de', 'en', 'es', 'fr', 'hi', 'id', 'it', 'ja', 'ko',
  'nl', 'pl', 'pt', 'ru', 'th', 'tr', 'uk', 'vi', 'zh-TW', 'zh',
]
const REQUIRED_KEYS = [
  '자막 전사 방식 선택',
  '자막이 없는 영상입니다. 전사 방식을 선택해 계속하세요.',
  '클라우드 전사 (설치 불필요 · 추천)',
  '모델 다운로드 없이 음성 전사 지원 공급자를 연결해 바로 사용하세요',
  '지금 사용',
  '로컬 전사 (무료 · 오프라인)',
  '로컬 Whisper(base 약 145 MB) 원클릭 설치, 오디오는 업로드되지 않습니다',
  'SRT 자막이 있나요? 바로 업로드',
  '음성 없음 / 게임 화면만? 전사 건너뛰기(자막 없음)',
  '클라우드 전사 · 추천',
  '로컬 전사 · 무료 오프라인',
  '플랫폼 자막이 있으면 자동 사용하며, 없을 때 이 설정으로 전사합니다.',
]

function flatten(node) {
  if (node == null || typeof node === 'boolean') return []
  if (Array.isArray(node)) return node.flatMap(flatten)
  if (!React.isValidElement(node)) return [node]
  if (typeof node.type === 'function') {
    try { return [node, ...flatten(node.type(node.props))] } catch { return [node] }
  }
  return [node, ...flatten(node.props?.children)]
}

test('empty Home hides premature Whisper issue while subtitle-less file surfaces it and skipTranscription bypasses it', () => {
  const mod = loadTs(path.join(ROOT, 'src/features/studio/importReadiness.ts'), {})
  const report = {
    analysis_mode: 'auto',
    ready: true,
    vision_available: true,
    checks: {
      analysis: { ok: true, code: 'configured', repair: 'none' },
      transcription: { ok: false, code: 'whisper_not_installed', repair: 'install_whisper' },
      visual: { ok: true, code: 'optional', repair: 'none' },
      ffmpeg: { ok: true, code: 'available', repair: 'none' },
    },
  }

  // 1. Empty Home (no local file, no resolved subtitle-less URL): zero premature Whisper intrusion!
  const emptyHomeIssues = mod.visibleIssues(report, false, { source: 'link', hasSourceInput: false })
  assert.equal(emptyHomeIssues.length, 0)

  // 2. Local file without SRT: surfaces transcription gate
  const fileIssues = mod.visibleIssues(report, false, { source: 'file', hasSourceInput: true })
  assert.equal(fileIssues.length, 1)
  assert.equal(fileIssues[0].key, 'transcription')
  assert.equal(mod.submissionBlock(report, false, true, { source: 'file', hasSourceInput: true }), 'transcription')

  // 3. Visual-first escape hatch (skipTranscription: true): never blocked by missing Whisper!
  assert.equal(
    mod.submissionBlock(report, false, true, { source: 'file', hasSourceInput: true, skipTranscription: true }),
    null,
  )
  assert.equal(
    mod.visibleIssues(report, false, { source: 'file', hasSourceInput: true, skipTranscription: true }).length,
    0,
  )
})

test('CalmAsrChoiceCard uses soft hairline borders (never heavy black) and renders visual-first secondary link', () => {
  const src = fs.readFileSync(path.join(ROOT, 'src/features/studio/CalmAsrChoiceCard.tsx'), 'utf8')
  assert.equal(/#18181[bB]|1\.5px\s+solid\s+black|solid\s+#000/i.test(src), false, 'Must never use heavy solid black borders')
  assert.ok(src.includes('클라우드 전사 (설치 불필요 · 추천)'))
  assert.ok(src.includes('로컬 전사 (무료 · 오프라인)'))
  assert.ok(src.includes('SRT 자막이 있나요? 바로 업로드'))
  assert.ok(src.includes('음성 없음 / 게임 화면만? 전사 건너뛰기(자막 없음)'))
})

test('DefaultModels groups Cloud ASR above Local Whisper, consumes dynamic large-v3-turbo/recommended metadata, and hides uninstalled SenseVoice', () => {
  const Select = () => null
  const i18n = { t: (k, v) => v ? Object.keys(v).reduce((o, n) => o.replace(`{{${n}}}`, String(v[n])), k) : k }
  const DefaultModels = loadTs(path.join(ROOT, 'src/features/settings/DefaultModels.tsx'), {
    react: { ...React, useState: initial => [initial, () => {}] },
    antd: { Select },
    'react-i18next': { useTranslation: () => {} },
    '../../i18n': i18n,
    '../../ui': { Icon: { Check: () => null, Help: () => null } },
  }).default

  const settings = {
    version: 1,
    saved: true,
    connections: [
      { id: 'c1', provider: 'openai', name: 'OpenAI', has_key: true, enabled: true, validation_status: 'ok' },
    ],
    analysis: { connection_id: 'c1', model: 'gpt-4o', capability: 'multimodal', model_source: 'preset' },
    vision: null,
    cover: null,
    transcription: { provider: 'whisper_local', model: 'base', model_source: 'preset' },
    cover_enabled: false,
    allow_send_frame: true,
    analysis_mode: 'auto',
    allow_visual_screening: true,
  }
  const lists = {
    c1: {
      source: 'live',
      preview: false,
      models: [
        { id: 'gpt-4o', analysis: true, capability: 'multimodal' },
        { id: 'whisper-1', asr: true, asr_supported: true },
      ],
    },
  }
  const whisperModels = [
    { name: 'base', size: '~145 MB', status: 'available', recommended: false },
    { name: 'large-v3-turbo', size: '~1.6 GB', status: 'available', recommended: true },
  ]

  const tree = DefaultModels({
    settings,
    lists,
    whisperModels,
    sensevoiceInstalled: false,
    onChange() {},
  })

  const select = flatten(tree).find(node => node.type === Select && node.props['aria-label'] === '음성을 자막으로')
  assert.ok(select, 'Transcription Select must render')
  const groups = select.props.options
  assert.equal(groups.length, 2)
  assert.equal(groups[0].label, '클라우드 전사 · 추천')
  assert.equal(groups[1].label, '로컬 전사 · 무료 오프라인')
  assert.ok(groups[0].options.some(o => o.label.includes('whisper-1')))

  const turboOpt = groups[1].options.find(o => o.value === 'large-v3-turbo')
  assert.ok(turboOpt, 'Dynamic whisperModels must populate large-v3-turbo')
  assert.ok(turboOpt.hint.includes('~1.6 GB') && turboOpt.hint.includes('이 기기에 추천'))
  assert.equal(groups[1].options.some(o => o.value === 'sensevoice'), false, 'Uninstalled SenseVoice must be hidden')
})

test('all 20 UI locales carry non-empty translations for all ASR unified smooth UX keys', () => {
  for (const lang of EXPECTED_LANGS) {
    const file = path.join(LOCALES_DIR, `${lang}.json`)
    assert.ok(fs.existsSync(file), `Missing locale file ${lang}.json`)
    const catalog = JSON.parse(fs.readFileSync(file, 'utf8'))
    for (const key of REQUIRED_KEYS) {
      assert.equal(typeof catalog[key], 'string', `${lang}: missing key "${key}"`)
      assert.ok(catalog[key].trim().length > 0, `${lang}: empty key "${key}"`)
    }
  }
})

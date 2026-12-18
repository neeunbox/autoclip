const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { loadTs } = require('./load-ts.cjs')

const ROOT = path.resolve(__dirname, '..')

test('safeStudioProperties allowlists rating_trigger and issue_tags and drops unknown tags', () => {
  const wf = loadTs(path.join(ROOT, 'src/analytics/workflow.ts'), {
    './posthog': { captureBusinessEvent: () => {}, isAnalyticsEnabled: () => true },
    './failureCodes': { ERROR_CODE: /^[a-z0-9_]+$/ },
  })
  const clean = wf.safeStudioProperties({
    output_rating: 'unusable',
    rating_trigger: 'card_dislike',
    issue_tags: ['text_overlap', 'cover_text', 'evil_free_text', 'text_overlap'],
    template: 'editorial',
    strategy_id: 'xiaohongshu',
  })
  assert.equal(clean.output_rating, 'unusable')
  assert.equal(clean.rating_trigger, 'card_dislike')
  assert.equal(clean.issue_tags, 'text_overlap,cover_text')
  assert.equal(clean.template, 'editorial')
  assert.equal(clean.strategy_id, 'xiaohongshu')

  const invalid = wf.safeStudioProperties({
    rating_trigger: 'unknown_trigger',
    issue_tags: ['not_a_real_tag'],
  })
  assert.equal(invalid.rating_trigger, undefined)
  assert.equal(invalid.issue_tags, undefined)
})

test('OutputVariantCard wires card dislike button and all 20 locales carry feedback keys', () => {
  const card = fs.readFileSync(path.join(ROOT, 'src/features/studio/OutputVariantCard.tsx'), 'utf8')
  assert.match(card, /studio-card-dislike-btn/)
  assert.match(card, /Icon\.ThumbsDown/)
  assert.match(card, /trigger=\{feedbackMode\}/)

  const keys = [
    '결과가 아쉬운가요? 피드백 보내기',
    '어떤 점이 아쉬웠나요? (복수 선택 가능)',
    '자막/제목 겹침',
    '썸네일 문구 오류',
    '화면 크롭/구도 어색함',
    '클립 구간 선택 아쉬움',
    '자막/음성 싱크 문제',
    '구체적인 내용을 남겨주세요 (선택)',
    '영상과 자막 내용은 전송되지 않습니다',
    '提交反馈',
    '피드백이 접수되었습니다. 템플릿과 편집 품질 개선에 반영하겠습니다.',
  ]
  const localesDir = path.join(ROOT, 'src/i18n/locales')
  const files = fs.readdirSync(localesDir).filter(f => f.endsWith('.json'))
  assert.equal(files.length, 21)
  for (const file of files) {
    const data = JSON.parse(fs.readFileSync(path.join(localesDir, file), 'utf8'))
    for (const key of keys) {
      assert.ok(data[key] && data[key].trim(), `${file} missing translation for "${key}"`)
    }
  }
})

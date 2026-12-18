// F1/F2: exercise the real TypeScript errorText (not a mirror).
const { test } = require('node:test')
const assert = require('node:assert/strict')
const path = require('node:path')
const { loadTs } = require('./load-ts.cjs')

const { errorText } = loadTs(path.join(__dirname, '../src/features/studio/errorText.ts'))
const fail = data => ({ message: 'Request failed with status code 422', response: { data } })

test('string detail wins', () => {
  assert.equal(errorText(fail({ detail: '「설정 → 서비스 제공자 및 모델」에서 키를 바꾸세요', error: { message: '일반 오류' } })), '「설정 → 서비스 제공자 및 모델」에서 키를 바꾸세요')
})

test('validation array: the specific field hint beats the generic envelope (F2)', () => {
  const data = {
    detail: [{ field: 'body.connections.0.base_url', message: '키나 쿼리 파라미터가 없는 HTTP(S) API 주소를 입력해 주세요' }],
    error: { code: 'VALIDATION_ERROR', message: '요청 매개변수 검증 실패' },
  }
  assert.equal(errorText(fail(data)), '키나 쿼리 파라미터가 없는 HTTP(S) API 주소를 입력해 주세요')
  assert.equal(errorText(fail({ detail: [{ msg: 'FastAPI 기본 msg' }] })), 'FastAPI 기본 msg')
})

test('envelope only, then axios message fallback', () => {
  assert.equal(errorText(fail({ error: { message: '연결 검증에 실패했습니다' } })), '연결 검증에 실패했습니다')
  assert.equal(errorText(fail({})), 'Request failed with status code 422')
  assert.equal(errorText(null), '요청에 실패했습니다. 다시 시도하세요.')
})

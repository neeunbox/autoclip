const { test } = require('node:test')
const assert = require('node:assert/strict')
const path = require('node:path')
const { loadTs } = require('./load-ts.cjs')

const presentation = loadTs(path.resolve(__dirname, '../src/features/studio/failurePresentation.ts'))
const { presentFailure, resolveFailureCause, isKnownBudgetFailure } = presentation
const BUDGET = '이번 제작이 시간 제한을 넘어 중지되었습니다. 다시 시도하세요. 서비스가 계속 느리면 더 빠른 모델로 바꿔 보세요.'

function same(listInput, detailInput) {
  const list = presentFailure(listInput)
  const detail = presentFailure(detailInput)
  assert.deepEqual(
    { status: list.status, step: list.step, reason: list.reason, outcome: list.outcome, primary: list.primary },
    { status: detail.status, step: detail.step, reason: detail.reason, outcome: detail.outcome, primary: detail.primary },
  )
  return list
}

test('budget timeout is the same on the list and the detail, and is not an add-provider prompt', () => {
  const cause = {
    error: BUDGET,
    error_code: 'job_budget',
    failure_stage: 'analyze',
    phase: 'production',
    llm_calls: 9,
    billable_calls_before_failure: 8,
    connectionCount: 1,
    preservedCount: 0,
  }
  const view = same(cause, { ...cause })
  assert.equal(view.step, '분석')
  assert.equal(view.reason, BUDGET)
  assert.equal(view.outcome, '이번에는 쓸 수 있는 결과가 없습니다')
  assert.equal(view.primary.label, '이번 제작을 다시 시도')
  assert.equal(view.technical.requests, 9)
  assert.equal(view.technical.successes, 8)
  assert.equal(view.reason.includes('다른 서비스 제공업체를 추가하세요'), false)
})

test('an old timeout row is budget only when the stored sentence is the budget sentence', () => {
  assert.equal(isKnownBudgetFailure('timeout', BUDGET), true)
  assert.equal(isKnownBudgetFailure('timeout', '모델 응답 시간이 초과되었습니다. 서비스와 네트워크를 확인한 뒤 다시 시도하세요. 로컬 모델은 서비스가 계속 실행 중인지 확인하세요.'), false)
  const provider = same(
    { error: '모델 응답 시간이 초과되었습니다. 서비스와 네트워크를 확인한 뒤 다시 시도하세요. 로컬 모델은 서비스가 계속 실행 중인지 확인하세요.', error_code: 'timeout', failure_stage: 'analyze', connectionCount: 1, preservedCount: 0 },
    { error: '모델 응답 시간이 초과되었습니다. 서비스와 네트워크를 확인한 뒤 다시 시도하세요. 로컬 모델은 서비스가 계속 실행 중인지 확인하세요.', error_code: 'timeout', failure_stage: 'analyze', connectionCount: 1, preservedCount: 0 },
  )
  assert.equal(provider.primary.label, '재시도')
  assert.equal(provider.reason.includes('다른 서비스 제공업체를 추가하세요'), false)
})

test('screening is not labeled as download, and a missing stage is not guessed', () => {
  const screening = same(
    { error: '선별 중 비정상 종료', error_code: 'unexpected', failure_stage: 'screening', preservedCount: 0 },
    { error: '선별 중 비정상 종료', error_code: 'unexpected', failure_stage: 'screening', preservedCount: 0 },
  )
  assert.equal(screening.step, '선별')
  const missing = presentFailure({ error: '선별 중 비정상 종료', error_code: 'unexpected', preservedCount: 0 })
  assert.equal(missing.step, null)
})

test('kept results lead with viewing them, and a download connection does not open model settings', () => {
  const kept = same(
    { error: '이후 제작이 실패했습니다', error_code: 'provider_error', failure_stage: 'render', preservedCount: 2 },
    { error: '이후 제작이 실패했습니다', error_code: 'provider_error', failure_stage: 'render', preservedCount: 2 },
  )
  assert.equal(kept.primary.id, 'view_results')
  assert.equal(kept.outcome, '완성 영상 {{count}}개를 남겨 두었습니다')
  const download = same(
    { error: '동영상 다운로드가 시간 초과되었거나 네트워크가 끊겼습니다. 네트워크를 확인한 뒤 다시 시도하거나 다른 동영상 링크로 바꾸세요.', error_code: 'connection', failure_stage: 'ingest', preservedCount: 0 },
    { error: '동영상 다운로드가 시간 초과되었거나 네트워크가 끊겼습니다. 네트워크를 확인한 뒤 다시 시도하거나 다른 동영상 링크로 바꾸세요.', error_code: 'connection', failure_stage: 'download', preservedCount: 0 },
  )
  assert.equal(download.step, '下载')
  assert.equal(download.primary.label, '재시도')
})

test('the card sentence stays short when the stored error is a long vendor message', () => {
  const vendor = 'Traceback (most recent call last): provider returned ' + 'x'.repeat(400) + ' sk-secret'
  const cases = [
    { error: vendor, error_code: 'timeout', failure_stage: 'analyze', brief: '응답 시간이 초과되었습니다. 다시 시도할 수 있습니다.' },
    { error: vendor, error_code: 'job_budget', failure_stage: 'production', brief: '제작 시간이 너무 길어 멈췄습니다.' },
    { error: vendor, error_code: 'connection', failure_stage: 'download', brief: '다운로드 중에 네트워크가 끊겼습니다.' },
    { error: vendor, error_code: 'connection', failure_stage: 'render', brief: '네트워크가 끊겼습니다. 다시 시도할 수 있습니다.' },
    { error: vendor, error_code: 'service_restarted', failure_stage: 'production', brief: '앱이 다시 시작되어 이번 제작이 중단되었습니다.' },
    { error: vendor, error_code: 'llm_auth_invalid', upstream_error_type: 'invalid_key', brief: '키 또는 권한에 문제가 있습니다. 설정에서 확인해 주세요.' },
    { error: vendor, error_code: 'insufficient_quota', upstream_error_type: 'insufficient_quota', brief: '사용 한도를 모두 썼습니다. 잔액을 확인해 주세요.' },
    { error: vendor, error_code: 'rate_limited', brief: '요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.' },
    { error: vendor, error_code: 'unexpected', brief: '제작이 중단되었습니다. 다시 시도할 수 있습니다.' },
  ]
  for (const item of cases) {
    const view = presentFailure({ ...item, preservedCount: 0 })
    assert.equal(view.brief, item.brief)
    assert.equal(view.brief.length < 40, true)
    assert.equal(view.brief.includes('sk-secret'), false)
    assert.equal(view.reason.startsWith('Traceback'), false)
    assert.notEqual(view.reason, vendor.slice(0, view.reason.length))
    assert.equal(view.primary !== null, true)
  }
  const kept = presentFailure({ error: vendor, error_code: 'timeout', preservedCount: 2 })
  assert.equal(kept.primary.id, 'view_results')
  assert.equal(kept.outcome, '완성 영상 {{count}}개를 남겨 두었습니다')
})

test('a receipt for this run wins over a placeholder generation', () => {
  const resolved = resolveFailureCause({
    analysis: { error_code: 'job_budget', failure_stage: 'analyze', phase: 'production', llm_calls: 9 },
    generation: { error_code: 'validation', error: '자동으로 만든 완성 영상이 없습니다. 후보 클립을 골라 계속 만들 수 있습니다' },
    receipt: { error_code: 'job_budget', failure_stage: 'analyze' },
  })
  assert.equal(resolved.error_code, 'job_budget')
  assert.equal(resolved.failure_stage, 'analyze')
  const mismatched = resolveFailureCause({
    analysis: { error_code: 'rate_limited', failure_stage: 'production', error: '요청이 너무 많습니다. 잠시 후 다시 시도하세요.' },
    generation: { error_code: 'validation', error: '자동으로 만든 완성 영상이 없습니다. 후보 클립을 골라 계속 만들 수 있습니다' },
    receipt: null,
  })
  assert.equal(mismatched.error_code, 'rate_limited')
})

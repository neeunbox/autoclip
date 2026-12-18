import { t } from '../../i18n'
import { useTranslation } from 'react-i18next'
import type { TrialResultLike } from './trialRunResult'
import { showTrialFailedBadge, trialEstimateParts, trialFailureDetail, trialLines } from './trialRunResult'

/** Three-line trial result + estimate. Yellow badge when any check failed. */
export function TrialRunPanel({
  result,
  trialStatus,
}: {
  result?: TrialResultLike | null
  trialStatus?: 'passed' | 'failed' | 'unchecked'
}) {
  useTranslation()
  const lines = trialLines(result)
  const estimate = trialEstimateParts(result)
  const failureDetail = trialFailureDetail(result)
  const badge = showTrialFailedBadge({ trial_status: trialStatus })
    || (result?.probe_kind === 'trial' && result.trial_passed === false)
  if (!lines.length && !badge) return null
  return (
    <div className="ac-trial-run" data-testid="trial-run-panel">
      {badge && (
        <p className="ac-note ac-note--warn" role="status" data-testid="trial-failed-badge">
          {t('시범 실행 미통과')}
        </p>
      )}
      {lines.length > 0 && (
        <ul className="ac-trial-run-lines" style={{ listStyle: 'none', padding: 0, margin: '8px 0' }}>
          {lines.map(line => (
            <li
              key={line.key}
              data-tone={line.tone}
              style={{
                color: line.tone === 'fail' ? 'var(--ac-danger, #b45309)' : line.tone === 'warn' ? '#a16207' : 'var(--ac-sub)',
                fontSize: 13,
                lineHeight: 1.6,
              }}
            >
              {t(line.label)}
            </li>
          ))}
        </ul>
      )}
      {failureDetail && (
        <p className="ac-note ac-note--warn" data-testid="trial-failure-reason">
          {failureDetail.status !== undefined
            ? t(failureDetail.key, { status: failureDetail.status })
            : t(failureDetail.key)}
        </p>
      )}
      {estimate && (
        <p className="ac-note" data-testid="trial-estimate">
          {t('약 30분 소재: 약 {{n}}회 요청, 약 {{m}}분', { n: estimate.n, m: estimate.m })}
        </p>
      )}
    </div>
  )
}

export default TrialRunPanel

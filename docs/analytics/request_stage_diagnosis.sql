-- 요청 단위 소요 시간 진단. 요청 수이며 출력 attempt 분모가 아님.
-- 버전과 UTC 구간을 반드시 고정함. 설치 검수는 environment 를 validation 으로 두며 production 에 섞이면 안 됨.
-- 옛 버전의 other / render 는 소급해 채우지 않음. attempt ID 가 없으면 기기+시간 구간으로 정확한 작업 소속을 추정하지 않음.
SELECT
  toString(properties.app_version) AS app_version,
  toString(properties.provider) AS provider,
  toString(properties.model) AS model,
  coalesce(nullIf(toString(properties.stage), ''), '(missing)') AS request_stage,
  toString(properties.outcome) AS outcome,
  count() AS requests,
  round(avg(toFloat(properties.duration_ms)) / 1000, 2) AS avg_seconds,
  round(max(toFloat(properties.duration_ms)) / 1000, 2) AS max_seconds
FROM events
WHERE event = 'llm_request_finished'
  AND toString(properties.app_version) = {app_version}
  AND toString(properties.analytics_environment) = {environment}
  AND toString(properties.runtime) = 'desktop'
  AND timestamp >= toDateTime({date_from}, 'UTC')
  AND timestamp < toDateTime({date_to}, 'UTC')
GROUP BY app_version, provider, model, request_stage, outcome
ORDER BY requests DESC;

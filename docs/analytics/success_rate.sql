-- 1.5.7 출력 성공률(v4 기준). 종료 이벤트는 백엔드가 보내고 대시보드 병합 후 동기화함. studio_generation_finished / studio_production_finished 는 백엔드
-- settle_attempt 가 디스크 저장 후 한 번씩 보냄(runtime=desktop, analytics_environment 는 여전히 AUTOCLIP_BUILD_ENVIRONMENT).
-- 프론트는 이 두 이벤트를 더 보내지 않음(백엔드와 분모 중복 방지). 분자와 분모 모두 이 두 종료 이벤트이며, 옮길 별도 시작 이벤트는 없음.
-- 이 파일은 #416 위에서 (attempt_sequence, leaf, ts) 기준 마지막 시도를 취하고 unknown_flows / 그림 6 을 출력함. 쿼리 자체는 바꾸지 않음.
-- 기준은 docs/analytics/TRACKING_PLAN.md §6–§7 참고. 모든 쿼리가 같은 base / c 정의를 공유함.
--
-- 분모가 0(드문 날짜 / 버전 / 빈 구간)이면 비율은 NaN 이 아니라 NULL 을 반환함(R20 #142: nullIf(분모, 0)).
-- 매개변수(릴리스/보고 시 치환, now() - 7d 이동 구간은 더 쓰지 않음):
--   {date_from}          고정 UTC 시작(포함), 예: '2026-10-09 00:00:00'
--   {date_to}            고정 UTC 끝(미포함), 예: '2026-10-16 00:00:00'
--   {internal_cohort_id} 내부 계정 cohort id(project 450605 는 현재 641509)
--   {release_1_5_7}      1.5.7 정식 배포 시각(UTC, 포함). GitHub Release 의 published_at 형식은
--                        YYYY-MM-DDTHH:MM:SSZ 이며, 작은따옴표를 붙인 'YYYY-MM-DD HH:MM:SS'(T 와 Z 제거)로 채움.
--   {release_1_5_8}      1.5.8 정식 배포 시각(UTC, 포함). 형식은 위와 같음.
--   {release_1_5_9}      1.5.9 정식 배포 시각(UTC, 포함). 형식은 위와 같음.
--                        RELEASE_CHECKLIST.md 3.5 Promote 를 실행하는 사람이 PostHog 프로젝트 450605
--                        대시보드의 이 파일 insight 마다 채워 넣음(version_releases 해당 버전의 released_at_text).
--                        이 파일에 날짜를 고정하지 않음. 빈 문자열 '' 은 아직 안 채웠다는 뜻이며, 그 버전 이벤트는 모두 집계하지 않음.
--                        1.5.6 이하는 표에 없음.
--
-- 정의:
--   attempt  = 종료된 시도 1회, attempt_id 로 중복 제거(마지막 행 사용). attempt_id 가 없는 과거 행은 이벤트 uuid 로 셈.
--   flow     = 사용자의 출력 흐름 1회: retry_of 를 따라 재시도 체인 루트까지 거슬러 올라가(최대 4단계) 루트 attempt 의 flow_id 를 씀.
--              결과는 그 흐름 / 재시도 체인의 마지막 attempt 이며 정렬 키는 (attempt_sequence, leaf, ts): 먼저 attempt_sequence
--              (백엔드가 돌려준 프로젝트 내 순번, #419. 없으면 0 이라 순번 있는 attempt 가 항상 옛 attempt 뒤에 옴), 다음은 leaf
--              (retry_of 체인 끝 = 다시 재시도되지 않은 attempt), ts(관측 시각)는 동률 정리에만 씀(이벤트 순서가 뒤바뀌어 와도 결과는 같음).
--   알 수 없는 흐름 = attempt_sequence 가 없고 체인 끝이 둘 이상인 흐름(#419 이전, 같은 flow_id 로 여러 attempt, 어느 것이
--              마지막인지 증명 불가): 그림 1 / 그림 5 의 흐름 분자·분모에서 빼고 unknown_flows 로 따로 셈(R26 #362). attempt 단위는 영향 없음.
--              attempt 가 하나이거나 retry_of 체인이 온전한 옛 흐름은 그대로 계산함.
--   person   = person_id(distinct_id / 기기 아님).
--   success  = outcome IN ('completed','success'). partial 은 성공으로 치지 않고 partial-delivery 비율로 따로 셈.
--   전체 기준 분모 제외(user_hard, 명확한 사용자 행동만 제외):
--     outcome = cancelled；error_code IN (authentication, llm_auth_invalid, invalid_key, insufficient_quota,
--     llm_not_configured, cancelled, user_cancelled)；upstream_error_type IN (invalid_key, insufficient_quota, permission_denied)。
--   제품 기준 분모 추가 제외(user_x):error_code IN (connection, source_too_short, source_no_audio, source_unreadable, source_blocked, source_not_found)。
--   두 기준 모두 제품 실패로 셈(제외 안 함): whisper_not_installed, service_restarted, model_not_found, bad_endpoint
--   (error_code 또는 upstream_error_type).
-- analytics_environment = 'production' 이고 runtime = 'desktop' 인 것만 보며 내부 cohort 는 제외함.
-- validation / development 는 위 필터로 제외됨. production 으로 찍힌 내부 계정은 {internal_cohort_id} 로 제외함.
-- 옛 1.5.7 내부 테스트 빌드도 production + desktop 이고 내부 cohort 둘 다 비어 있어 환경과 cohort 로 구분 불가.
-- version_releases 표는 공개 버전에 배포 시각 하한을 둠: timestamp >= released_at(포함)일 때만 집계.
-- 1.5.6 이하는 표에 없어 이 하한의 영향을 받지 않음. 이벤트에 commit·빌드 시각이 없으며 여기서 필드를 추가하거나 cohort 를 바꾸지 않음.
-- 그림 5 는 여전히 app_version 으로 묶음.
--   frame_extract_failed(로컬 프레임 추출 실패, 1.5.7 R11)는 제품 실패이며 두 기준 분모에 모두 들어가고 어느 제외 목록에도 없음.
--   frame_extract_subtitle_fallback / source_too_long_subtitle_route / vision_*_subtitle_fallback 는 성공한 출력에 붙는
--   degrade_reason(자막 경로로 강등)이며 실패 코드가 아님, 그림 6 참고.

-- 그림 1: 일별 시도별 / 흐름별 성공률(전체 + 제품)과 partial-delivery 비율
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(toString(coalesce(properties.flow_id, properties.attempt_id, toString(uuid))), timestamp) AS fid,
    argMax(person_id, timestamp) AS pid,
    max(timestamp) AS ts,
    -- R25 #346: the backend receipt's per-project attempt sequence (NULL on rows from before #419)
    max(toInt(properties.attempt_sequence)) AS seq,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue,
    argMax(coalesce(toString(properties.failure_stage), '(없음)'), timestamp) AS stage,
    argMax(toString(properties.app_version), timestamp) AS v,
    argMax(coalesce(toString(properties.retry_of), ''), timestamp) AS rof
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), chained AS (
  -- retry chain: follow retry_of up to 4 hops to the chain root, the flow is the root's flow.
  SELECT b.*,
    multiIf(p4.aid != '', p4.fid, p3.aid != '', p3.fid, p2.aid != '', p2.fid, p1.aid != '', p1.fid, b.fid) AS chain_fid,
    multiIf(r.retried != '', 0, 1) AS leaf
  FROM base b
  LEFT JOIN base p1 ON b.rof = p1.aid
  LEFT JOIN base p2 ON p1.rof = p2.aid
  LEFT JOIN base p3 ON p2.rof = p3.aid
  LEFT JOIN base p4 ON p3.rof = p4.aid
  -- R26 #362: leaf = no other attempt retries this one (the end of a retry_of chain); orders legacy flows
  LEFT JOIN (SELECT DISTINCT rof AS retried FROM base WHERE rof != '') r ON r.retried = b.aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x,
    (o = 'success' OR NOT user_hard) AS qual_all,
    (o = 'success' OR NOT user_x) AS qual
    , (ifNull(seq, 0), leaf, ts) AS ord
  FROM chained
), flows AS (
  -- per-flow outcome = the LAST attempt in the flow / retry chain
  SELECT chain_fid AS fid, max(ts) AS fts, argMax(o, ord) AS fo, argMax(qual, ord) AS fq, argMax(qual_all, ord) AS fqa,
    -- R26 #362: a flow with no attempt_sequence and more than one chain end has no provable last attempt: unknown
    (countIf(seq IS NOT NULL) = 0 AND sum(leaf) > 1) AS unknown FROM c GROUP BY chain_fid
), d1 AS (
  SELECT toDate(ts) AS d, countIf(o = 'success') AS ok, countIf(qual_all) AS q_all, countIf(qual) AS q_prod,
    countIf(o = 'partial' AND qual) AS partial_n
  FROM c GROUP BY d
), d2 AS (
  SELECT toDate(fts) AS d, countIf(fo = 'success' AND NOT unknown) AS flow_ok, countIf(fqa AND NOT unknown) AS fq_all,
    countIf(fq AND NOT unknown) AS fq_prod, countIf(unknown) AS unknown_n FROM flows GROUP BY d
)
SELECT toString(d1.d) AS dt, d1.ok AS ok,
  round(d1.ok / nullIf(d1.q_all, 0), 3) AS overall_attempt_rate, round(d1.ok / nullIf(d1.q_prod, 0), 3) AS product_attempt_rate,
  round(d2.flow_ok / nullIf(d2.fq_all, 0), 3) AS overall_flow_rate, round(d2.flow_ok / nullIf(d2.fq_prod, 0), 3) AS product_flow_rate,
  round(d1.partial_n / nullIf(d1.q_prod, 0), 3) AS partial_delivery_rate,
  d1.q_all AS q_all, d1.q_prod AS q_prod, d2.flow_ok AS flow_ok, d2.fq_all AS fq_all, d2.fq_prod AS fq_prod,
  d2.unknown_n AS unknown_flows
FROM d1 LEFT JOIN d2 ON d1.d = d2.d
ORDER BY dt;

-- 그림 2: 사람별(person_id) 첫 유효 출력 성공률(전체 + 제품)
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(person_id, timestamp) AS pid,
    max(timestamp) AS ts,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x,
    (o = 'success' OR NOT user_hard) AS qual_all,
    (o = 'success' OR NOT user_x) AS qual
  FROM base
), p AS (
  SELECT pid, argMinIf(o, ts, qual_all) AS f_all, argMinIf(o, ts, qual) AS f_prod,
    countIf(qual_all) > 0 AS has_all, countIf(qual) > 0 AS has_prod
  FROM c GROUP BY pid
)
SELECT countIf(has_all AND f_all = 'success') AS overall_first_ok, countIf(has_all) AS overall_people,
  round(overall_first_ok / nullIf(overall_people, 0), 3) AS overall_first_rate,
  countIf(has_prod AND f_prod = 'success') AS product_first_ok, countIf(has_prod) AS product_people,
  round(product_first_ok / nullIf(product_people, 0), 3) AS product_first_rate
FROM p;

-- 그림 3: 실패 유형(failure_stage × error_code × 원인), attempt 로 중복 제거
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue,
    argMax(coalesce(toString(properties.failure_stage), '(없음)'), timestamp) AS stage
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x
  FROM base
)
SELECT stage, if(ec = '', '(없음)', ec) AS error_code, o AS outcome,
  multiIf(user_hard, 'user_both', user_x, 'user_product_only', 'product') AS attribution, count() AS attempts
FROM c WHERE o != 'success'
GROUP BY stage, error_code, outcome, attribution
ORDER BY attempts DESC;

-- 그림 4: 모델 요청 업스트림 오류(진단용, 성공률 분모 아님)
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
)
SELECT
  properties.provider AS provider,
  properties.upstream_error_type AS upstream_error_type,
  count() AS events
FROM events
LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
WHERE event = 'llm_request_finished'
  AND toString(properties.analytics_environment) = 'production'
  AND properties.outcome = 'error'
  AND timestamp >= toDateTime({date_from}, 'UTC')
  AND timestamp < toDateTime({date_to}, 'UTC')
  AND person_id NOT IN COHORT {internal_cohort_id}
  -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
  AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
GROUP BY provider, upstream_error_type
ORDER BY events DESC;


-- 그림 5: 버전별(app_version) 시도별 / 흐름별 성공률(전체 + 제품)과 partial-delivery 비율
-- 그림 1 과 같은 base / chained / c. 흐름은 마지막 attempt 의 버전으로 묶음
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(toString(coalesce(properties.flow_id, properties.attempt_id, toString(uuid))), timestamp) AS fid,
    argMax(person_id, timestamp) AS pid,
    max(timestamp) AS ts,
    -- R25 #346: the backend receipt's per-project attempt sequence (NULL on rows from before #419)
    max(toInt(properties.attempt_sequence)) AS seq,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue,
    argMax(coalesce(toString(properties.failure_stage), '(없음)'), timestamp) AS stage,
    argMax(toString(properties.app_version), timestamp) AS v,
    argMax(coalesce(toString(properties.retry_of), ''), timestamp) AS rof
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), chained AS (
  -- retry chain: follow retry_of up to 4 hops to the chain root, the flow is the root's flow.
  SELECT b.*,
    multiIf(p4.aid != '', p4.fid, p3.aid != '', p3.fid, p2.aid != '', p2.fid, p1.aid != '', p1.fid, b.fid) AS chain_fid,
    multiIf(r.retried != '', 0, 1) AS leaf
  FROM base b
  LEFT JOIN base p1 ON b.rof = p1.aid
  LEFT JOIN base p2 ON p1.rof = p2.aid
  LEFT JOIN base p3 ON p2.rof = p3.aid
  LEFT JOIN base p4 ON p3.rof = p4.aid
  -- R26 #362: leaf = no other attempt retries this one (the end of a retry_of chain); orders legacy flows
  LEFT JOIN (SELECT DISTINCT rof AS retried FROM base WHERE rof != '') r ON r.retried = b.aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x,
    (o = 'success' OR NOT user_hard) AS qual_all,
    (o = 'success' OR NOT user_x) AS qual
    , (ifNull(seq, 0), leaf, ts) AS ord
  FROM chained
), flows AS (
  SELECT chain_fid AS fid, argMax(v, ord) AS fv, argMax(o, ord) AS fo, argMax(qual, ord) AS fq, argMax(qual_all, ord) AS fqa,
    -- R26 #362: a flow with no attempt_sequence and more than one chain end has no provable last attempt: unknown
    (countIf(seq IS NOT NULL) = 0 AND sum(leaf) > 1) AS unknown FROM c GROUP BY chain_fid
), v1 AS (
  SELECT v, countIf(o = 'success') AS ok, countIf(qual_all) AS q_all, countIf(qual) AS q_prod,
    countIf(o = 'partial' AND qual) AS partial_n
  FROM c GROUP BY v
), v2 AS (
  SELECT fv AS v, countIf(fo = 'success' AND NOT unknown) AS flow_ok, countIf(fqa AND NOT unknown) AS fq_all,
    countIf(fq AND NOT unknown) AS fq_prod, countIf(unknown) AS unknown_n FROM flows GROUP BY fv
)
SELECT v1.v AS app_version, v1.ok AS ok,
  round(v1.ok / nullIf(v1.q_all, 0), 3) AS overall_attempt_rate, round(v1.ok / nullIf(v1.q_prod, 0), 3) AS product_attempt_rate,
  round(v2.flow_ok / nullIf(v2.fq_all, 0), 3) AS overall_flow_rate, round(v2.flow_ok / nullIf(v2.fq_prod, 0), 3) AS product_flow_rate,
  round(v1.partial_n / nullIf(v1.q_prod, 0), 3) AS partial_delivery_rate,
  v1.q_all AS q_all, v1.q_prod AS q_prod, v2.flow_ok AS flow_ok, v2.fq_all AS fq_all, v2.fq_prod AS fq_prod,
  v2.unknown_n AS unknown_flows
FROM v1 LEFT JOIN v2 ON v1.v = v2.v
ORDER BY app_version;

-- 그림 6: 자막 경로로 강등된 성공 출력(degrade_reason, 실패 아님. 제외 목록에 없음), attempt 로 중복 제거
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
)
SELECT degrade_reason, count() AS attempts
FROM (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.degrade_reason), ''), timestamp) AS degrade_reason
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    -- HogQL 에서 매칭 안 된 LEFT JOIN 은 NULL 이 아니라 '' 이 되므로 표 밖 버전(1.5.6 이하)도 통과시켜야 함.
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
)
WHERE o_raw IN ('completed', 'success')
  AND degrade_reason IN ('vision_unavailable_subtitle_fallback', 'vision_invalid_subtitle_fallback',
                         'frame_extract_subtitle_fallback', 'source_too_long_subtitle_route',
                         'visual_production_subtitle_fallback', 'visual_local_quick_cut_fallback',
                         'visual_empty_local_quick_cut_fallback', 'subtitle_local_quick_cut_fallback')
GROUP BY degrade_reason
ORDER BY attempts DESC;

-- 그림 7(M1): 한 번에 성공한 비율
-- 구간 안에 attempt_index_on_device = 1 인 종료 이벤트가 한 번 이상 있는 기기. 분자는 그 첫 attempt 가 성공한 기기.
-- attempt_index_on_device 가 없는 과거 행은 이 그림에서 뺌(M1 배포 전에는 '첫 번째'를 판정할 수 없음).
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(person_id, timestamp) AS pid,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    max(toInt(properties.attempt_index_on_device)) AS attempt_index
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), firsts AS (
  SELECT pid,
    max(if(attempt_index = 1 AND o_raw IN ('completed', 'success'), 1, 0)) AS first_ok,
    max(if(attempt_index = 1, 1, 0)) AS has_first
  FROM base
  WHERE attempt_index IS NOT NULL AND attempt_index >= 1
  GROUP BY pid
)
SELECT
  countIf(has_first = 1) AS devices_with_first_attempt,
  countIf(first_ok = 1) AS first_try_success_devices,
  round(countIf(first_ok = 1) / nullIf(countIf(has_first = 1), 0), 3) AS first_try_success_rate
FROM firsts;

-- 그림 8(M1): 한 번도 성공 못 한 비율(구간 안에 출력 종료 이벤트는 있으나 성공이 한 번도 없는 기기)
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(person_id, timestamp) AS pid,
    argMax(toString(properties.outcome), timestamp) AS o_raw
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), devices AS (
  SELECT pid,
    countIf(o_raw IN ('completed', 'success')) AS ok_n,
    count() AS attempts
  FROM base
  GROUP BY pid
)
SELECT
  count() AS active_devices,
  countIf(ok_n = 0) AS never_succeeded_devices,
  round(countIf(ok_n = 0) / nullIf(count(), 0), 3) AS never_succeeded_rate
FROM devices
WHERE attempts > 0;

-- 그림 9(M1): provider 별 기기 단위 성공률(F1 provider_quality_report 와 같은 형태: 기기·provider 마다 마지막 유효 attempt)
-- 제품 기준 제외는 그림 1 의 user_x 와 같음. F1 JSON schema 는 바꾸지 않음.
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(person_id, timestamp) AS pid,
    max(timestamp) AS ts,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue,
    argMax(toString(properties.provider), timestamp) AS provider
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
    AND toString(properties.provider) != ''
  GROUP BY aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x
  FROM base
), qualified AS (
  SELECT * FROM c WHERE o = 'success' OR NOT user_x
), per_device AS (
  SELECT pid, provider, argMax(o, ts) AS latest_outcome
  FROM qualified
  GROUP BY pid, provider
)
SELECT
  provider,
  count() AS devices,
  countIf(latest_outcome = 'success') AS success_devices,
  round(countIf(latest_outcome = 'success') / nullIf(count(), 0), 3) AS success_rate
FROM per_device
GROUP BY provider
ORDER BY success_rate DESC, devices DESC;


-- ---------------------------------------------------------------------------
-- 그림 10: service_restarted 를 crash_exit × crash_stage 로 나눔(1.5.9)
-- ---------------------------------------------------------------------------
-- 기준: 위 그림과 같은 production / desktop / cohort / {date_from}/{date_to}.
-- studio_generation_finished 이고 error_code = service_restarted 이고 restart_reason = crash.
-- 속성은 모두 열거형/구간값이며 원본 종료 코드는 없음. 이벤트 단위로 셈(distinct_id 는 더 쓰지 않음).
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
)
SELECT
  toString(properties.crash_exit) AS crash_exit,
  toString(properties.crash_stage) AS crash_stage,
  count() AS restarts
FROM events
LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
WHERE event = 'studio_generation_finished'
  AND toString(properties.analytics_environment) = 'production'
  AND toString(properties.runtime) = 'desktop'
  AND timestamp >= toDateTime({date_from}, 'UTC')
  AND timestamp < toDateTime({date_to}, 'UTC')
  AND person_id NOT IN COHORT {internal_cohort_id}
  AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  AND toString(properties.error_code) = 'service_restarted'
  AND toString(properties.restart_reason) = 'crash'
GROUP BY 1, 2
ORDER BY restarts DESC;


-- ---------------------------------------------------------------------------
-- 그림 11: 기본 성공과 대체 경로 성공 분리(v1.7.0 #882 fallback_origin)
-- ---------------------------------------------------------------------------
-- 기준: 그림 1 / 그림 5 와 완전히 같은 production / desktop / cohort / {date_from}/{date_to} / attempt_id 중복 제거와 user_x 분모.
-- 목적: #882 로컬 빠른 대체 자르기(fallback_origin = 'local_quick_cut')를 기본 AI 성공과 엄격히 나눠 전체 성공률이 부풀려지지 않게 함.
WITH version_releases AS (
  SELECT '1.5.7' AS app_version, {release_1_5_7} AS released_at_text
  UNION ALL
  SELECT '1.5.8' AS app_version, {release_1_5_8} AS released_at_text
  UNION ALL
  SELECT '1.5.9' AS app_version, {release_1_5_9} AS released_at_text
), base AS (
  SELECT
    toString(coalesce(properties.attempt_id, toString(uuid))) AS aid,
    argMax(toString(properties.app_version), timestamp) AS v,
    argMax(toString(properties.outcome), timestamp) AS o_raw,
    argMax(coalesce(toString(properties.error_code), ''), timestamp) AS ec,
    argMax(coalesce(toString(properties.upstream_error_type), ''), timestamp) AS ue,
    argMax(coalesce(toString(properties.fallback_origin), ''), timestamp) AS fo
  FROM events
  LEFT JOIN version_releases vr ON vr.app_version = toString(properties.app_version)
  WHERE event IN ('studio_generation_finished', 'studio_production_finished')
    AND toString(properties.analytics_environment) = 'production'
    AND toString(properties.runtime) = 'desktop'
    AND timestamp >= toDateTime({date_from}, 'UTC')
    AND timestamp < toDateTime({date_to}, 'UTC')
    AND person_id NOT IN COHORT {internal_cohort_id}
    AND (vr.app_version IS NULL OR vr.app_version = '' OR (vr.released_at_text != '' AND timestamp >= toDateTime(nullIf(vr.released_at_text, ''), 'UTC')))
  GROUP BY aid
), c AS (
  SELECT *,
    multiIf(o_raw IN ('completed', 'success'), 'success', o_raw = 'partial', 'partial', o_raw IN ('cancelled', 'canceled'), 'cancelled', 'error') AS o,
    (o = 'cancelled'
      OR ec IN ('authentication', 'llm_auth_invalid', 'invalid_key', 'insufficient_quota', 'llm_not_configured', 'cancelled', 'user_cancelled')
      OR ue IN ('invalid_key', 'insufficient_quota', 'permission_denied')) AS user_hard,
    (user_hard OR ec IN ('connection', 'source_too_short', 'source_no_audio', 'source_unreadable', 'source_blocked', 'source_not_found', 'source_unsupported')) AS user_x,
    (o = 'success' OR NOT user_x) AS qual
  FROM base
), agg AS (
  SELECT
    v AS app_version,
    countIf(o = 'success') AS ok,
    countIf(o = 'success' AND fo = '') AS native_ok,
    countIf(o = 'success' AND fo = 'local_quick_cut') AS fallback_ok,
    countIf(qual) AS q_prod
  FROM c
  GROUP BY v
)
SELECT
  app_version,
  ok,
  native_ok,
  fallback_ok,
  q_prod,
  round(ok / nullIf(q_prod, 0), 3) AS product_attempt_rate,
  round(native_ok / nullIf(q_prod, 0), 3) AS native_attempt_rate,
  round(fallback_ok / nullIf(ok, 0), 3) AS fallback_share_of_ok
FROM agg
ORDER BY app_version DESC;

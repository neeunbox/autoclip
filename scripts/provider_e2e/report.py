"""Write the e2e summary artifact (JSON + Markdown). No secrets."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION, SUCCESS_RATE_THRESHOLD
from .judge import judge_suite
from .mask import redact


def write_report(path: Path, report: dict[str, Any], extras: list[str] | None = None) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = redact({**report, 'schema_version': SCHEMA_VERSION}, extras)
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    markdown = path.with_suffix('.md')
    markdown.write_text(render_markdown(clean), encoding='utf-8')
    return clean


def render_markdown(report: dict[str, Any]) -> str:
    verdict = judge_suite(report)
    lines = [
        f"# Provider e2e — {report.get('suite', 'unknown')}",
        '',
        f"- 판정: {'통과' if verdict['passed'] else '실패' if not verdict.get('skipped') else '건너뜀'}",
        f"- 커밋: `{report.get('commit') or 'unknown'}`",
        f"- 성공해야 함: {verdict.get('should_succeed_n', 0)}건, 성공률 "
        f"{_pct(verdict.get('should_succeed_rate'))}(기준 {SUCCESS_RATE_THRESHOLD:.0%})",
        f"- 차단되어야 함: {verdict.get('should_block_n', 0)}건,"
        f"{'모두 시작 전에 차단되었고 billable_calls_before_failure = 0' if verdict.get('should_block_passed') else '100% 차단 미충족'}",
        f"- 장애 주입: {verdict.get('fault_n', 0)}건,"
        f"{'예상한 UpstreamErrorType대로 백오프하거나 이어서 실행함' if verdict.get('fault_passed') else '예상과 다름'}",
    ]
    if report.get('mode'):
        lines.append(f"- live 모드: `{report['mode']}`")
    if report.get('iso_week') is not None:
        lines.append(f"- ISO 주차: {report['iso_week']}")
    budget = report.get('budget') or {}
    if budget:
        lines.append(
            f"- 예산: 이번 달 추정 ¥{budget.get('spent_cny', 0):.2f} + 이번 회차 추정 ¥{budget.get('estimate_cny', 0):.2f}"
            f" / 월 상한 ¥{budget.get('cap_cny', 0):.0f}; 이번 회차 실제 ¥{report.get('spent_cny', 0):.2f}"
        )
    if report.get('reason'):
        lines.append(f"- 설명: {report['reason']}")
    if verdict.get('history_note'):
        lines.append(f"- 롤링 윈도우: {verdict['history_note']}")
    for reason in verdict.get('reasons') or []:
        lines.append(f"- 실패 원인: {reason}")
    skipped = report.get('skipped_providers') or []
    if skipped:
        lines.append('- 건너뛴 실제 서비스 제공사: ' + ', '.join(
            f"{item.get('id')}({item.get('reason')})" for item in skipped
        ))
    for item in report.get('providers') or []:
        cost = item.get('spent_cny')
        cost_bit = f", 추정 ¥{cost:.2f}" if isinstance(cost, (int, float)) else ''
        lines.append(
            f"- {item.get('label') or item.get('id')}: 모델 `{item.get('model')}` "
            f"({item.get('model_source') or 'default'}) "
            f"{item.get('should_succeed_passed')}/{item.get('should_succeed_n')} 성공해야 함, "
            f"{item.get('should_block_passed')}/{item.get('should_block_n')} 차단되어야 함"
            f"{cost_bit}"
        )
    lines += [
        '',
        '| 케이스 | 기대 | 결과 | 오류 코드 | error_class | HTTP | billable | 추정 비용 |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |',
    ]
    for row in report.get('cases') or []:
        billed = row.get('billable_calls_before_failure')
        if billed is None:
            billed = row.get('billable_calls', 0)
        outcome = '중단' if row.get('aborted') else ('통과' if row.get('passed') else '실패')
        cost = row.get('estimated_cost_cny')
        cost_text = f'{cost:.2f}' if isinstance(cost, (int, float)) else '—'
        lines.append(
            f"| {row.get('label') or row.get('id')} | {row.get('expect')} | "
            f"{outcome} | {row.get('error_code') or '—'} | "
            f"{row.get('error_class') or row.get('upstream_error_type') or row.get('expected_upstream_error_type') or '—'} | "
            f"{row.get('http_status') or '—'} | "
            f"{billed} | {cost_text} |"
        )
    lines.append('')
    return '\n'.join(lines) + '\n'


def _pct(value: float | None) -> str:
    if value is None:
        return '—'
    return f'{value:.1%}'


def merge_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    cases = []
    skipped = []
    for report in reports:
        cases.extend(report.get('cases') or [])
        skipped.extend(report.get('skipped_providers') or [])
        if report.get('status') == 'skipped' and report.get('suite') == 'live':
            skipped.append({'id': 'live', 'reason': report.get('reason') or 'live suite skipped'})
    live = next((report for report in reports if report.get('suite') == 'live'), None)
    merged = {
        'schema_version': SCHEMA_VERSION,
        'suite': 'combined' if len(reports) > 1 else (reports[0].get('suite') if reports else 'combined'),
        'commit': next((report.get('commit') for report in reports if report.get('commit')), None),
        'cases': cases,
        'skipped_providers': skipped,
        'parts': [{'suite': report.get('suite'), 'status': report.get('status')} for report in reports],
    }
    if live:
        for key in (
            'mode', 'iso_week', 'budget', 'providers', 'window', 'spent_cny',
            'run_id', 'case_records', 'planned',
        ):
            if live.get(key) is not None:
                merged[key] = live[key]
    return merged

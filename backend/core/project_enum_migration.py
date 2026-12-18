"""projects.status / projects.project_type의 이전 값을 현재 열거형 이름으로 바꾼다.

시작 시 실행되며 멱등이다. 데스크톱 앱과 Docker 모두 별도의 Alembic 마이그레이션 단계가 없고,
``create_all``도 기존 SQLite 행을 바꾸지 않으므로, 정리 작업은 테이블 생성 뒤에 둔다.

규칙(이 두 필드만 바꾸고 프로젝트는 삭제하지 않는다):

- 이미 멤버 이름(``PENDING``)인 것은 그대로 둔다
- 멤버 value(``pending``)는 대응하는 이름(``PENDING``)으로 바꾼다
- 식별할 수 없는 status(삭제된 ``cancelled`` / ``CANCELLED`` 포함)는 ``FAILED``로 바꾼다
- 식별할 수 없는 project_type은 ``DEFAULT``로 바꾼다

수동 확인(업그레이드 전, 선택 사항)::

    SELECT status, COUNT(*) FROM projects GROUP BY status;
    SELECT project_type, COUNT(*) FROM projects GROUP BY project_type;
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from backend.models.lenient_enum import match_enum_member
from backend.models.project import ProjectStatus, ProjectType

logger = logging.getLogger(__name__)

_COLUMNS = (
    ("status", ProjectStatus, ProjectStatus.FAILED),
    ("project_type", ProjectType, ProjectType.DEFAULT),
)


def normalize_legacy_project_enums(engine: Engine) -> int:
    """현재 열거형으로 바로 읽을 수 없는 프로젝트 행을 고쳐 쓴다. 갱신된 행 수를 반환한다."""
    inspector = inspect(engine)
    if not inspector.has_table("projects"):
        return 0
    present = {col["name"] for col in inspector.get_columns("projects")}
    updated = 0
    with engine.begin() as conn:
        for column, enum_cls, fallback in _COLUMNS:
            if column not in present:
                continue
            updated += _rewrite_column(conn, column, enum_cls, fallback)
    return updated


def _rewrite_column(conn, column: str, enum_cls, fallback) -> int:
    rows = conn.execute(text(f"SELECT DISTINCT {column} FROM projects")).fetchall()
    changed = 0
    for (raw,) in rows:
        if not isinstance(raw, str):
            continue
        matched = match_enum_member(enum_cls, raw)
        target = matched.name if matched is not None else fallback.name
        if target == raw:
            continue
        result = conn.execute(
            text(f"UPDATE projects SET {column} = :target WHERE {column} = :raw"),
            {"target": target, "raw": raw},
        )
        count = result.rowcount or 0
        changed += count
        logger.info("프로젝트 %s: %r → %s (%s행)", column, raw, target, count)
    return changed

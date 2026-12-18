"""읽을 때 알 수 없는 열거형 값 때문에 LookupError를 던지지 않는 SQLAlchemy Enum.

SQLAlchemy의 Enum은 기본적으로 PEP 435 멤버의 **이름**(``PENDING``)을 데이터베이스에 기록하며,
``.value``(``pending``)가 아니다. 결과 처리기 ``_object_value_for_elem``은 이름으로만 조회하며,
일치하지 않으면 ``LookupError``를 던져 ``Query.all()``이 통째로 실패한다.

데스크톱 / Docker의 SQLite는 열거형을 VARCHAR로 저장하므로, 이전 행에는 다음과 같은 값이 남을 수 있다:

- 코드에서 삭제된 멤버 이름. 예: ``ProjectStatus.CANCELLED``(2025-08-06 제거)
- 멤버의 value 형태(``PENDING``이 아닌 ``pending``)
- 그 밖의 임의 문자열(``validate_strings``는 기본값이 False이므로 기록 시 막지 않는다)

이 타입은 조회에 실패했을 때, value로 일치시킬 수 있으면 그 멤버를 그대로 반환하고, 나머지는 ``fallback``을 반환한다.
"""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import Enum as SAEnum

logger = logging.getLogger(__name__)

# dialect 적응 과정에서 타입 객체가 복사되며 사용자 정의 생성자 인자는 따라오지 않는다. 열거형 클래스별로 fallback을 기억해 둔다.
_FALLBACKS: dict = {}
_warned: set = set()


def match_enum_member(enum_cls: Optional[type], raw):
    """멤버 이름 또는 value로 매칭한다. 일치하지 않으면 None을 반환하며 fallback은 쓰지 않는다."""
    if raw is None or enum_cls is None:
        return None
    if isinstance(raw, enum_cls):
        return raw
    if isinstance(raw, str):
        member = enum_cls.__members__.get(raw)
        if member is not None:
            return member
        for member in enum_cls:
            if raw == member.value:
                return member
    return None


class LenientEnum(SAEnum):
    """알 수 없는 데이터베이스 값은 쿼리 전체를 실패시키는 대신 fallback으로 읽는다."""

    def __init__(self, *enums, fallback=None, **kw):
        enum_cls = None
        if len(enums) == 1 and isinstance(enums[0], type):
            enum_cls = enums[0]
        if enum_cls is not None and fallback is not None:
            _FALLBACKS[enum_cls] = fallback
        super().__init__(*enums, **kw)
        if fallback is not None:
            self.fallback = fallback
        else:
            self.fallback = _FALLBACKS.get(self.enum_class)

    def _object_value_for_elem(self, elem: str):
        try:
            return super()._object_value_for_elem(elem)
        except LookupError:
            enum_cls = self.enum_class
            matched = match_enum_member(enum_cls, elem)
            if matched is not None:
                return matched
            fallback = self.fallback if self.fallback is not None else _FALLBACKS.get(enum_cls)
            if fallback is None:
                raise
            self._warn_once(elem, fallback)
            return fallback

    def _warn_once(self, elem, fallback) -> None:
        key = (getattr(self, "name", None), elem if isinstance(elem, str) else repr(elem))
        if key in _warned:
            return
        _warned.add(key)
        shown = elem if isinstance(elem, str) else repr(elem)
        if len(shown) > 80:
            shown = shown[:80] + "…"
        logger.warning(
            "데이터베이스 열거형 %s에 식별되지 않는 값 %r이 있어, 읽을 때 %s(으)로 처리합니다",
            getattr(self, "name", None),
            shown,
            getattr(fallback, "name", fallback),
        )

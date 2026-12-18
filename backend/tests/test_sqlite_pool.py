"""파일 SQLite는 더 이상 연결을 QueuePool에 쌓아 두면 안 된다(#175).

데스크톱의 여러 진입점에서 동시에 QueuePool limit of size 5 overflow 10 reached가 났다.
근본 원인은 next(get_db())가 제너레이터를 버려 finally의 close()가 실행되지 않고 연결이 반환되지 않는 것이다.
증상 스택은 get_multi에서 멈추지만, 새는 것은 더 일찍 열고 닫지 않은 세션이다.
"""

from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool, StaticPool

from backend.core.database import is_memory_sqlite, sqlite_engine_kwargs


def test_memory_sqlite_keeps_static_pool_file_sqlite_uses_bounded_queue_pool():
    assert is_memory_sqlite("sqlite://")
    assert is_memory_sqlite("sqlite:///:memory:")
    assert not is_memory_sqlite("sqlite:///autoclip.db")
    assert sqlite_engine_kwargs("sqlite:///:memory:")["poolclass"] is StaticPool
    assert sqlite_engine_kwargs("sqlite://")["poolclass"] is StaticPool
    file_kwargs = sqlite_engine_kwargs("sqlite:///autoclip.db")
    assert file_kwargs["poolclass"] is QueuePool
    assert file_kwargs["poolclass"] is not StaticPool
    assert 1 <= file_kwargs["pool_size"] <= 8
    assert file_kwargs["pool_recycle"] > 0


def test_configured_engine_matches_url():
    from backend.core import database as db

    url = str(db.engine.url)
    if "sqlite" not in url:
        pytest.skip("non-sqlite engine")
    if is_memory_sqlite(url):
        assert isinstance(db.engine.pool, StaticPool)
    else:
        assert isinstance(db.engine.pool, QueuePool)
        assert not isinstance(db.engine.pool, StaticPool)


def test_abandoned_get_db_exhausts_queue_pool_session_scope_does_not(tmp_path):
    """같은 작은 풀에서 제너레이터를 버리면 시간이 초과되고, session_scope는 반복해서 빌려 쓸 수 있다."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'pool.db'}",
        connect_args={"check_same_thread": False},
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.2,
    )
    Session = sessionmaker(bind=engine)

    def get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    leaked = []

    def leak_once():
        gen = get_db()
        leaked.append(gen)
        db = next(gen)
        db.execute(text("SELECT 1"))

    leak_once()
    with pytest.raises(SATimeoutError):
        leak_once()

    for gen in leaked:
        gen.close()
    assert engine.pool.checkedout() == 0

    @contextmanager
    def session_scope():
        db = Session()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    for _ in range(8):
        with session_scope() as db:
            db.execute(text("SELECT 1"))
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_session_scope_returns_connection_after_error(tmp_path, monkeypatch):
    from backend.core import database as dbmod

    engine = create_engine(
        f"sqlite:///{tmp_path / 'scope.db'}",
        connect_args={"check_same_thread": False},
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.2,
    )
    monkeypatch.setattr(dbmod, "SessionLocal", sessionmaker(bind=engine))

    with pytest.raises(RuntimeError):
        with dbmod.session_scope() as db:
            db.execute(text("SELECT 1"))
            raise RuntimeError("boom")

    assert engine.pool.checkedout() == 0
    with dbmod.session_scope() as db:
        db.execute(text("SELECT 1"))
    assert engine.pool.checkedout() == 0
    engine.dispose()


def test_request_and_worker_paths_do_not_drop_get_db():
    root = Path(__file__).resolve().parents[2]
    for rel in (
        "backend/api/v1/projects.py",
        "backend/pipeline/import_errors.py",
        "backend/pipeline/runner.py",
    ):
        text = (root / rel).read_text(encoding="utf-8")
        assert "next(get_db())" not in text, rel

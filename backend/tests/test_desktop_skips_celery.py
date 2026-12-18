"""Desktop Studio must not spawn a Celery worker."""
from pathlib import Path


def test_desktop_main_does_not_launch_celery():
    text = (Path(__file__).resolve().parents[1] / 'desktop_main.py').read_text(encoding='utf-8')
    assert 'Studio 작업은 이 프로세스의 스레드 풀에서 실행된다' in text
    assert 'celery_app.worker_main' not in text
    assert "'-m', 'celery'" not in text

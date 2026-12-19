"""Exercise concurrent legacy downloads without network, models or user data."""
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace


def test_concurrent_downloads_ignore_stale_files_and_reach_whisper(tmp_path, monkeypatch):
    import yt_dlp
    from backend.api.v1 import youtube
    from backend.core import config, database, path_utils
    from backend.services import project_service
    from backend.services.auto_pipeline_service import auto_pipeline_service
    from backend.utils import speech_recognizer

    temp = tmp_path / 'temp'
    temp.mkdir()
    (temp / 'stale.mp4').write_bytes(b'wrong video')
    (temp / 'stale.srt').write_text('wrong subtitles')
    monkeypatch.setenv('AUTOCLIP_DATA_DIR', str(tmp_path))
    monkeypatch.setattr(config, 'get_data_directory', lambda: tmp_path)
    monkeypatch.setattr(path_utils, 'get_project_directory', lambda pid: tmp_path / 'projects' / pid)
    from backend.models.project import Project
    projects = {pid: Project(id=pid, name=pid, processing_config={}) for pid in ['one', 'two']}
    monkeypatch.setattr(project_service, 'ProjectService', lambda db: SimpleNamespace(get=projects.get))
    monkeypatch.setattr(database, 'SessionLocal', lambda: SimpleNamespace(commit=lambda: None, close=lambda: None))
    async def progress(*args): pass
    started = []
    async def start(pid):
        started.append(pid)
        return {'status':'started'}
    monkeypatch.setattr(youtube, 'update_project_download_progress', progress)
    monkeypatch.setattr(auto_pipeline_service, 'auto_start_pipeline', start)
    monkeypatch.setattr(youtube, 'download_tasks', {pid: SimpleNamespace() for pid in projects})
    barrier = threading.Barrier(2)
    folders = []
    class Downloader:
        def __init__(self, options): self.options = options
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def download(self, urls):
            folder = Path(self.options['outtmpl']).parent
            folders.append(folder)
            (folder / 'same-title.mp4').write_bytes(urls[0].encode())
            barrier.wait(timeout=10)
    monkeypatch.setattr(yt_dlp, 'YoutubeDL', Downloader)
    transcribed = []
    def transcribe(video, **kwargs):
        transcribed.append(video.read_bytes())
        result = video.with_suffix('.srt')
        result.write_text(video.read_text())
        return result
    monkeypatch.setattr(speech_recognizer, 'generate_subtitle_for_video', transcribe)
    async def run():
        await asyncio.gather(*(youtube.process_youtube_download_task(
            pid, SimpleNamespace(url=pid, browser=None, project_name=pid), pid
        ) for pid in projects))
    asyncio.run(run())
    assert len(set(folders)) == 2
    assert all(f.parent == temp for f in folders)
    assert sorted(transcribed) == [b'one', b'two']
    assert sorted(started) == ['one', 'two']
    for pid in projects:
        assert youtube.download_tasks[pid].status == 'completed'
        raw = tmp_path / 'projects' / pid / 'raw'
        assert (raw / 'input.mp4').read_bytes() == pid.encode()
        assert (raw / 'input.srt').read_text() == pid
    assert (temp / 'stale.mp4').read_bytes() == b'wrong video'


def test_link_download_blocking_work_runs_off_the_event_loop(tmp_path, monkeypatch):
    """Subtitle generation and thumbnail fetching must not block the server's event loop."""
    from backend.api.v1 import async_task_manager, bilibili, youtube
    from backend.core import database, path_utils
    from backend.services import project_service
    from backend.utils import download_recovery, speech_recognizer

    seen = {}
    loop_thread = threading.get_ident()

    def transcribe(video, **kwargs):
        seen.setdefault('subtitle', []).append(threading.get_ident())
        result = Path(video).with_suffix('.srt')
        result.write_text('1\n00:00:00,000 --> 00:00:01,000\nhi\n')
        return result

    monkeypatch.setattr(speech_recognizer, 'generate_subtitle_for_video', transcribe)
    monkeypatch.setattr(speech_recognizer, 'configured_whisper_model', lambda hint: hint)

    async def progress(*args):
        pass

    async def finalize(**kwargs):
        pass

    for module in (youtube, bilibili):
        monkeypatch.setattr(module, 'update_project_download_progress', progress)
        monkeypatch.setattr(module, 'finalize_downloaded_project', finalize)
    monkeypatch.setattr(youtube, 'download_tasks', {'t': SimpleNamespace()})
    monkeypatch.setattr(bilibili, 'download_tasks', {'t': SimpleNamespace()})
    monkeypatch.setattr(youtube, 'get_data_directory', lambda: tmp_path)
    monkeypatch.setattr(bilibili, 'get_data_directory', lambda: tmp_path)

    def fake_download(url, opts):
        folder = Path(opts['outtmpl']).parent
        (folder / 'v.mp4').write_bytes(b'video')

    monkeypatch.setattr(download_recovery, 'download_with_recovery', fake_download)

    video = tmp_path / 'bili.mp4'
    video.write_bytes(b'video')

    async def video_info(url, browser):
        return SimpleNamespace(title='title', uploader='u', duration=1, view_count=1)

    async def download(url, folder, browser):
        return {'video_path': str(video), 'subtitle_path': ''}

    monkeypatch.setattr(bilibili, 'get_bilibili_video_info', video_info)
    monkeypatch.setattr(bilibili, 'download_bilibili_video', download)

    thumb_threads = []

    def fetch(url):
        thumb_threads.append(threading.get_ident())
        return None

    monkeypatch.setattr(async_task_manager, 'fetch_thumbnail_data_uri', fetch)
    monkeypatch.setattr(database, 'SessionLocal', lambda: SimpleNamespace(commit=lambda: None, close=lambda: None))
    monkeypatch.setattr(path_utils, 'get_project_directory', lambda pid: tmp_path / 'projects' / pid)
    monkeypatch.setattr(
        project_service,
        'ProjectService',
        lambda db: SimpleNamespace(create_project=lambda data: SimpleNamespace(id='p1', thumbnail=None)),
    )

    async def noop_task(*args, **kwargs):
        return None

    monkeypatch.setattr(async_task_manager.task_manager, 'create_safe_task', noop_task)

    async def run():
        request = SimpleNamespace(url='u', browser=None, project_name='n')
        await youtube.process_youtube_download_task('t', request, 'p1')
        await bilibili.process_download_task('t', request, 'p1')
        await async_task_manager.create_download_project(
            async_task_manager.LinkDownloadRequest(url='https://x', project_name='n'),
            source_label='YouTube',
            info_key='youtube_info',
            info_payload={},
            thumbnail_url='https://x/t.jpg',
            task_cls=async_task_manager.LinkDownloadTask,
            tasks_store={},
            task_prefix='t',
            worker_coro=noop_task,
        )

    asyncio.run(run())
    assert len(seen['subtitle']) == 2 and thumb_threads
    assert loop_thread not in seen['subtitle'] + thumb_threads


def test_retry_youtube_redownload_registers_download_task(tmp_path, monkeypatch):
    """The YouTube branch of retry_processing must register its task, or the worker raises KeyError."""
    from backend.api.v1 import async_task_manager, projects, transcription_gate, youtube
    from backend.core import path_utils

    async def allow(project_id):
        pass

    monkeypatch.setattr(transcription_gate, 'for_project', allow)
    monkeypatch.setattr(path_utils, 'get_project_raw_directory', lambda pid: tmp_path / pid / 'raw')
    monkeypatch.setattr(youtube, 'download_tasks', {})
    scheduled = []

    async def create_safe_task(name, coro, *args):
        scheduled.append((name, coro, args))

    monkeypatch.setattr(async_task_manager.task_manager, 'create_safe_task', create_safe_task)
    project = SimpleNamespace(
        name='demo',
        status=SimpleNamespace(value='failed'),
        project_metadata={'source_url': 'https://www.youtube.com/watch?v=abc'},
    )
    service = SimpleNamespace(get=lambda pid: project)

    result = asyncio.run(projects.retry_processing('p1', project_service=service))

    task_id = result['download_task_id']
    assert youtube.download_tasks[task_id].project_id == 'p1'
    assert youtube.download_tasks[task_id].status == 'pending'
    assert scheduled and scheduled[0][2][0] == task_id


def test_auto_start_runs_again_after_a_project_is_downloaded_again(tmp_path, monkeypatch):
    """A finished project whose video is downloaded again must start without a server restart."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.core import config
    from backend.models import Base, Project, Task
    from backend.models.project import ProjectStatus
    from backend.services import auto_pipeline_service as module

    engine = create_engine(f"sqlite:///{tmp_path / 'auto.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    raw = tmp_path / 'projects' / 'p' / 'raw'
    raw.mkdir(parents=True)
    (raw / 'input.mp4').write_bytes(b'video')
    (raw / 'input.srt').write_text('1')
    submitted = []
    monkeypatch.setattr(module, 'SessionLocal', Session)
    monkeypatch.setattr(config, 'get_data_directory', lambda: tmp_path)
    monkeypatch.setattr(
        module, 'submit_video_pipeline_task',
        lambda pid, *args, **kwargs: submitted.append(pid) or {'success': True, 'task_id': 't'},
    )
    with Session() as db:
        db.add(Project(id='p', name='P', video_path=str(raw / 'input.mp4')))
        db.commit()
    service = module.AutoPipelineService()
    assert asyncio.run(service.auto_start_pipeline('p'))['status'] == 'started'
    assert asyncio.run(service.auto_start_pipeline('p'))['status'] == 'skipped'  # still processing
    with Session() as db:
        db.query(Task).delete()
        db.get(Project, 'p').status = ProjectStatus.PENDING  # finalize_downloaded_project does this
        db.commit()
    assert asyncio.run(service.auto_start_pipeline('p'))['status'] == 'started'
    assert submitted == ['p', 'p']
    engine.dispose()

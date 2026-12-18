"""
간소화된 파이프라인 어댑터 - 새 진행률 시스템 통합
"""

import logging
import os
import time
from typing import Dict, Any, Optional, Callable
from pathlib import Path

from backend.services.simple_progress import emit_progress, clear_progress
from backend.core.job_budget import JobDurationExceeded
from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted
from backend.utils.text_processor import TextProcessor
from backend.pipeline.failures import (
    PipelineFailure, HINT_LOWER_THRESHOLD, HINT_CHECK_FFMPEG, http_status_of,
    llm_key_failure, failure_from_speech_error, missing_subtitle_failure,
    cloud_transcription_failure,
    empty_timeline_failure,
)
from backend.pipeline.step1_outline import run_step1_outline
from backend.pipeline.step2_timeline import run_step2_timeline
from backend.pipeline.step3_scoring import run_step3_scoring
from backend.pipeline.step4_title import run_step4_title
from backend.core import llm_usage
from backend.pipeline.step5_clustering import run_step5_clustering
from backend.pipeline.step6_video import run_step6_video
from backend.services.studio import pipeline_resume

logger = logging.getLogger(__name__)

from backend.services.pipeline_adapter_parts.audio_window import (  # noqa: E402, F401
    _EMPTY_ASR_STREAK,
    _apply_source_window_to_srt,
    _cut_audio_window,
    _plan_source_window,
    _probe_audio_mean_volume_db,
    _transcription_empty_failure,
)
from backend.services.pipeline_adapter_parts.failure_attribution import (  # noqa: E402, F401
    _carry_attribution,
    _one_pass_pipeline_failure,
    is_local_fallback_eligible as _is_local_fallback_eligible_impl,
    preflight_llm as _preflight_llm_impl,
    run_local_fallback_slicer as _run_local_fallback_slicer_impl,
)
from backend.services.pipeline_adapter_parts.progress_mirror import (  # noqa: E402, F401
    STUDIO_PRODUCTION_MESSAGE,
    STUDIO_TRANSCRIBING_MESSAGE,
    TRANSCRIBE_DONE_SUBPERCENT,
    TRANSCRIBE_START_SUBPERCENT,
    TranscriptionProgress,
    mirror_studio_progress,
    transcription_subpercent,
)

class SimplePipelineAdapter:
    """간소화된 파이프라인 어댑터. 고정 단계 진행률 시스템을 사용합니다"""
    
    def __init__(self, project_id: str, task_id: str):
        self.project_id = project_id
        self.task_id = task_id

    def _prompt_files(self, project_dir: Path):
        """프로젝트 유형에 따라 prompt/<category>/를 선택합니다. 데스크톱 앱은 예전에 이를 전달한 적이 없어 카테고리 디렉터리가 사실상 무용지물이었습니다."""
        from backend.core.shared_config import get_prompt_files
        import json

        category = "default"
        meta_path = project_dir / "project.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                category = meta.get("video_category") or "default"
            except Exception:  # noqa: BLE001
                pass
        if category == "default":
            try:
                from backend.core.database import SessionLocal
                from backend.models.project import Project
                db = SessionLocal()
                try:
                    row = db.query(Project).filter(Project.id == self.project_id).first()
                    if row is not None and row.project_type is not None:
                        category = row.project_type.value if hasattr(row.project_type, "value") else str(row.project_type)
                finally:
                    db.close()
            except Exception:  # noqa: BLE001
                pass
        logger.info(f"카테고리 프롬프트 사용: {category}")
        return get_prompt_files(category)
        
    async def _generate_subtitle_automatically(self, video_path: str, metadata_dir: Path) -> Path:
        """
        자막 파일 자동 생성
        
        Args:
            video_path: 영상 파일 경로
            metadata_dir: 메타데이터 디렉터리
            
        Returns:
            생성된 SRT 파일 경로. 실패하면 None을 반환
        """
        from backend.utils.speech_recognizer import (
            SpeechRecognitionError,
            generate_subtitle_for_video,
        )
        from backend.services.cloud_transcription import CloudTranscriptionError
        from backend.core.failure_codes import sentence
        try:
            logger.info(f"영상 {video_path}의 자막 자동 생성 시작")
            
            # 진행률 업데이트
            from backend.services.simple_progress import emit_progress
            emit_progress(self.project_id, "SUBTITLE", "AI로 자막을 생성하는 중...", subpercent=TRANSCRIBE_START_SUBPERCENT)
            
            # 현재 선택한 전사 서비스로 자막 생성
            try:
                from pathlib import Path
                
                video_file_path = Path(video_path)
                if not video_file_path.exists():
                    logger.error(f"영상 파일이 존재하지 않습니다: {video_path}")
                    return None
                
                logger.info("선택한 전사 서비스로 자막 생성 시도")
                output_path = metadata_dir / f"{video_file_path.stem}.srt"
                from backend.utils.transcription_progress import reporting
                window = _plan_source_window(self.project_id)
                asr_input = video_file_path
                temp_audio = None
                shift = 0.0
                if window:
                    start, end = window
                    temp_audio = metadata_dir / f"source_window_{int(start)}_{int(end)}.wav"
                    logger.info('T2: cutting ASR audio window [%.1f, %.1f) from %s', start, end, video_file_path)
                    _cut_audio_window(video_file_path, start, end, temp_audio)
                    asr_input = temp_audio
                    shift = start
                try:
                    with reporting(TranscriptionProgress(self.project_id)):
                        srt_path = generate_subtitle_for_video(
                            asr_input,
                            output_path=output_path,
                            method="auto",
                            language="auto"
                        )
                finally:
                    TranscriptionProgress.finish_studio(self.project_id)
                    if temp_audio is not None:
                        try:
                            temp_audio.unlink(missing_ok=True)
                        except OSError:
                            logger.debug("임시 분할 오디오 정리 건너뜀: %s", temp_audio)

                if srt_path and srt_path.exists():
                    if window:
                        start, end = window
                        _apply_source_window_to_srt(Path(srt_path), start, end, shift=shift)
                    if not TextProcessor.has_usable_srt(Path(srt_path)):
                        raise _transcription_empty_failure(Path(video_path))
                    from backend.services.cloud_transcription import last_asr_info
                    asr_info = last_asr_info()
                    logger.info(
                        "전사로 자막 생성 성공: %s (provider=%s model=%s route=%s)",
                        srt_path,
                        asr_info.get('asr_provider', ''),
                        asr_info.get('asr_model', ''),
                        asr_info.get('asr_route', ''),
                    )
                    emit_progress(self.project_id, "SUBTITLE", "AI 자막 생성 완료", subpercent=TRANSCRIBE_DONE_SUBPERCENT)
                    return srt_path
                logger.warning("전사로 자막 생성 실패")
                    
            except (SpeechRecognitionError, CloudTranscriptionError, PipelineFailure,
                    ProjectDeleted, JobStopped, ServiceRestarted, JobDurationExceeded):
                raise
            except Exception as e:
                raise PipelineFailure('SUBTITLE', sentence('subtitle_setup'), code='subtitle_setup') from e
            
            logger.error("자막 생성 실패")
            return None
            
        except (SpeechRecognitionError, CloudTranscriptionError, PipelineFailure,
                ProjectDeleted, JobStopped, ServiceRestarted, JobDurationExceeded):
            raise
        except Exception as e:
            raise PipelineFailure('SUBTITLE', sentence('subtitle_setup'), code='subtitle_setup') from e
        
    @staticmethod
    def _preflight_llm() -> None:
        return _preflight_llm_impl()

    def _run_local_fallback_slicer(
        self,
        srt_path: Path,
        video_path: Path,
        metadata_dir: Path,
        platform_min_sec: float | None = None,
    ) -> list[dict[str, Any]]:
        return _run_local_fallback_slicer_impl(
            srt_path, video_path, metadata_dir, platform_min_sec=platform_min_sec
        )

    @staticmethod
    def _is_local_fallback_eligible(error: BaseException) -> bool:
        return _is_local_fallback_eligible_impl(error)

    def _find_clips_in_one_pass(
        self,
        srt_path: Path,
        metadata_dir: Path,
        platform_min_sec=None,
        platform_min_label='',
        video_path=None,
    ):
        """Titled clips from Editorial Clip Engine v2 (with v1 flag/fallback) over the whole transcript, or None to use legacy steps."""
        from backend.pipeline import clip_finder
        from backend.pipeline.clip_finder import ClipFinderError
        from backend.pipeline.step3_scoring import resolve_min_score_threshold
        from backend.services.studio.intelligence import text_json
        from backend.utils.text_processor import TextProcessor
        llm_usage.set_stage("clip_finder")
        emit_progress(self.project_id, "ANALYZE", "전체 내용을 읽으며 구간을 고르는 중")
        try:
            entries = TextProcessor.parse_srt(Path(srt_path))
            with llm_usage.timed("clip_finder"):
                clips, engine_meta = clip_finder.find_clips_with_fallback(
                    entries,
                    text_json,
                    threshold=resolve_min_score_threshold(),
                    video_path=video_path,
                    metadata_dir=metadata_dir,
                    window=clip_finder.window_size(),
                    platform_min_sec=platform_min_sec,
                    platform_min_label=platform_min_label,
                )
            self._last_clip_engine_meta = dict(engine_meta)
            return clips
        except ClipFinderError as error:
            # Only unusable model output may try a different analysis strategy.
            # Request, cancellation and budget errors must keep their original cause.
            logger.warning("한 번에 클립 선별이 불가능하여 단계별 분석으로 전환: %s", error)
            return None

    async def process_project_sync(self, input_video_path: str, input_srt_path: str, clips_only: bool = False,
                                   platform_min_sec: float | None = None, platform_min_label: str = '',
                                   *, resume: bool = True, fresh: bool = False) -> Dict[str, Any]:
        """
        프로젝트 동기 처리 - 간소화된 진행률 시스템 사용
        
        Args:
            input_video_path: 입력 영상 경로
            input_srt_path: 입력 SRT 경로
            clips_only: 빠른 영상 제작에는 제목이 붙은 클립 시간만 필요함: 주제 클러스터링(모델 호출 1회)과 클립별
                재인코딩(Studio는 원본에서 직접 렌더링)을 건너뛰어 모델 비용과 많은 CPU를 절약합니다.
            
        Returns:
            처리 결과
        """
        logger.info(f"프로젝트 처리 시작: {self.project_id}")
        
        try:
            # 이전 진행률 데이터 지우기
            clear_progress(self.project_id)
            
            # 필요한 디렉터리 구조 생성 - 올바른 경로 사용
            from backend.core.path_utils import get_project_directory
            project_dir = get_project_directory(self.project_id)
            metadata_dir = project_dir / "metadata"
            output_dir = project_dir / "output"
            metadata_dir.mkdir(parents=True, exist_ok=True)
            output_dir.mkdir(parents=True, exist_ok=True)
            # 프로젝트 내부 전용 출력 하위 디렉터리
            clips_output_dir = output_dir / "clips"
            collections_output_dir = output_dir / "collections"
            clips_output_dir.mkdir(parents=True, exist_ok=True)
            collections_output_dir.mkdir(parents=True, exist_ok=True)
            prompt_files = self._prompt_files(project_dir)
            
            # 1단계: 소재 준비. 먼저 LLM을 사용할 수 있는지 확인함. 그렇지 않으면 이후 모든 단계가 헛수고
            from backend.core.project_cancellation import checkpoint
            checkpoint(self.project_id)
            emit_progress(self.project_id, "INGEST", "소재 준비 완료")
            # 원본 영상이 가장 짧은 클립보다 짧거나, 오디오 트랙이 없는데 자막도 없는 경우: 자막 경로는 반드시 실패하므로 먼저 막고 모델은 호출하지 않음(RC156 #10/#11)
            # The one preflight (#418 rewrite), before any paid call, SRT attached or not: the source is decided
            # first (unreadable / under 1 s / too short / no audio without SRT), then transcription.
            from backend.services.studio import preflight
            video_path = Path(input_video_path)
            srt_candidate = Path(input_srt_path) if input_srt_path else (video_path.parent / 'input.srt')
            checked = preflight.preflight(preflight.ResolvedInputs(
                video_path, None if fresh else srt_candidate, entry='content'))
            if checked.source_failure is not None:
                raise checked.source_failure
            if not checked.ok:
                from backend.services.studio import readiness
                readiness.require_transcription(stage="SUBTITLE", srt_available=False)
                raise checked.asr_failure or PipelineFailure("SUBTITLE", "전사를 사용할 수 없습니다", code="subtitle_setup")
            self._preflight_llm()
            checkpoint(self.project_id)

            # Clear or decide resume before transcription / model steps
            video_path = Path(input_video_path)
            srt_candidate = Path(input_srt_path) if input_srt_path else (video_path.parent / 'input.srt')
            if fresh:
                pipeline_resume.clear_pipeline_cache(metadata_dir, raw_dir=video_path.parent)
                input_srt_path = None
                srt_candidate = video_path.parent / 'input.srt'
            decision = pipeline_resume.decide_resume(
                video=video_path,
                srt=srt_candidate if srt_candidate.is_file() else None,
                metadata_dir=metadata_dir,
                prompt_files=prompt_files,
                fresh=fresh,
                clips_only=clips_only,
                invalidate=True,
            ) if resume else {
                'resumed_from': 'none',
                'skip_transcription': TextProcessor.has_usable_srt(srt_candidate),
                'start_step': 'step1',
                'reuse_steps': frozenset(),
                'stamp_ok': False,
            }
            resumed_from = decision['resumed_from']
            reuse_steps = decision['reuse_steps']
            start_step = decision['start_step']
            logger.info(
                'R3 resume project=%s resumed_from=%s skip_transcription=%s start_step=%s fresh=%s',
                self.project_id, resumed_from, decision['skip_transcription'], start_step, fresh,
            )

            # 2단계: 자막 처리
            emit_progress(self.project_id, "SUBTITLE", "자막 처리 시작")
            
            reused_srt = Path(decision['srt_path']) if decision.get('srt_path') else srt_candidate
            if decision['skip_transcription'] and TextProcessor.has_usable_srt(reused_srt):
                logger.info(f"R3: 기존 SRT 파일 재사용: {reused_srt}")
                srt_path = reused_srt
            elif input_srt_path and TextProcessor.has_usable_srt(Path(input_srt_path)) and not fresh:
                logger.info(f"기존 SRT 파일 사용: {input_srt_path}")
                srt_path = Path(input_srt_path)
            else:
                from backend.utils.speech_recognizer import SpeechRecognitionError
                from backend.services.cloud_transcription import CloudTranscriptionError
                logger.warning("SRT 파일이 없어 자막 자동 생성을 시도합니다")
                try:
                    with llm_usage.timed("transcribe"):
                        srt_path = await self._generate_subtitle_automatically(input_video_path, metadata_dir)
                except CloudTranscriptionError as e:
                    raise cloud_transcription_failure(e) from e
                except SpeechRecognitionError as e:
                    raise failure_from_speech_error(str(e)) from e
                if not (srt_path and srt_path.exists()):
                    # 예전에는 여기서 빈 개요를 쓰고 끝까지 「성공」으로 처리되어, 사용자에게는 Completed · 0 클립으로 보였음
                    raise missing_subtitle_failure()
                if not TextProcessor.has_usable_srt(Path(srt_path)):
                    raise _transcription_empty_failure(Path(input_video_path))
                logger.info(f"자막 자동 생성 성공: {srt_path}")
                # Stamp source fingerprint as soon as transcription is accepted.
                # P1 #6: mark ASR origin so 「처음부터 다시 하기」 can safely delete only Whisper/cloud SRT.
                from backend.services.cloud_transcription import last_asr_info
                asr_extra = {k: v for k, v in last_asr_info().items() if v}
                pipeline_resume.write_stamp(
                    metadata_dir, video=video_path, prompt_files=prompt_files,
                    extra={'srt_origin': 'asr', **asr_extra},
                )

            # T2: existing / platform SRT still needs the source_window filter (ASR path already applied it).
            window = _plan_source_window(self.project_id)
            if window and srt_path and Path(srt_path).is_file():
                start, end = window
                filtered = metadata_dir / 'source_window.srt'
                # Skip re-filter when ASR already wrote absolute cues into the generated file.
                already = Path(srt_path).resolve() == filtered.resolve()
                if not already:
                    logger.info('T2: filtering SRT to source_window [%.1f, %.1f)', start, end)
                    srt_path = _apply_source_window_to_srt(Path(srt_path), start, end, shift=0.0, dest=filtered)

            # 빠른 영상 제작: 한 번에 클립 선별(전체 자막을 모델에 한 번에 전달); 불가능하면 예전 4단계로 되돌림
            checkpoint(self.project_id)
            titled_clips = None
            # When stamp matches and step4 exists, reuse titled clips (skip one-pass + steps).
            if clips_only and start_step == 'done' and 'step4' in reuse_steps:
                try:
                    titled_clips = pipeline_resume.load_json(metadata_dir / 'step4_titles.json')
                    if titled_clips:
                        logger.info('R3: 재사용 step4_titles.json（%d clips）', len(titled_clips))
                        outlines, timeline_data, scored_clips = [], [], titled_clips
                        emit_progress(self.project_id, "HIGHLIGHT", "구간 선택 완료", subpercent=40)
                except Exception as error:  # noqa: BLE001
                    logger.warning('R3: failed to reuse step4: %s', error)
                    titled_clips = None
            if titled_clips is None and clips_only and start_step in ('step1', 'done', None):
                # Model changed or no reusable steps: re-run one-pass (still skip transcription).
                if start_step != 'done' or not reuse_steps:
                    try:
                        titled_clips = self._find_clips_in_one_pass(
                            srt_path, metadata_dir, platform_min_sec, platform_min_label, video_path)
                    except (ProjectDeleted, JobStopped, ServiceRestarted, JobDurationExceeded, PipelineFailure):
                        raise
                    except Exception as error:
                        converted = _one_pass_pipeline_failure(error)
                        if converted is not None:
                            raise converted from None
                        raise
            if titled_clips is not None and start_step == 'done':
                pass  # already set outlines/timeline/scored above when reused
            elif titled_clips is not None:
                outlines, timeline_data, scored_clips = [], [], titled_clips
                emit_progress(self.project_id, "HIGHLIGHT", "구간 선택 완료", subpercent=40)
                # one-pass wrote step4; refresh stamp so next retry can skip
                pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
            else:
                try:
                    # Step 1: 개요 추출(자막이 비었거나 / 모델이 모두 실패하거나 / 파싱할 수 없으면 step1이 직접 PipelineFailure를 발생시킴)
                    if 'step1' in reuse_steps:
                        logger.info('R3: 재사용 Step 1 outline')
                        outlines = pipeline_resume.load_json(metadata_dir / 'step1_outline.json')
                    else:
                        logger.info("Step 1 실행: 개요 추출")
                        llm_usage.set_stage("outline")
                        outlines = run_step1_outline(srt_path, metadata_dir=metadata_dir, prompt_files=prompt_files)
                        pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
                    emit_progress(self.project_id, "SUBTITLE", "자막 처리 완료", subpercent=100)  # never behind the transcription band

                    # 3단계: 콘텐츠 분석
                    emit_progress(self.project_id, "ANALYZE", "콘텐츠 분석 시작")

                    # Step 2: 타임라인 추출
                    if 'step2' in reuse_steps:
                        logger.info('R3: 재사용 Step 2 timeline')
                        timeline_data = pipeline_resume.load_json(metadata_dir / 'step2_timeline.json')
                    else:
                        logger.info("Step 2 실행: 타임라인 추출")
                        llm_usage.set_stage("timeline")
                        timeline_data = run_step2_timeline(
                            metadata_dir / "step1_outline.json",
                            metadata_dir=metadata_dir,
                            prompt_files=prompt_files,
                        )
                        pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
                    if not timeline_data:
                        # Step 2 normally raises its observed failure. Keep the legacy
                        # fallback for callers returning [] without diagnostic data.
                        raise empty_timeline_failure(len(outlines))
                    emit_progress(self.project_id, "ANALYZE", "타임라인 추출 완료", subpercent=50)

                    # Step 3: 콘텐츠 점수 매기기
                    if 'step3' in reuse_steps:
                        logger.info('R3: 재사용 Step 3 scores')
                        scored_clips = pipeline_resume.load_json(metadata_dir / 'step3_high_score_clips.json')
                    else:
                        logger.info("Step 3 실행: 콘텐츠 점수 매기기")
                        llm_usage.set_stage("scoring")
                        scored_clips = run_step3_scoring(
                            metadata_dir / "step2_timeline.json",
                            metadata_dir=metadata_dir,
                            prompt_files=prompt_files,
                        )
                        pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
                    if not scored_clips:
                        from backend.pipeline.step3_scoring import resolve_min_score_threshold
                        raise PipelineFailure(
                            "ANALYZE",
                            f"점수 필터를 통과한 구간이 없습니다(후보 {len(timeline_data)}개, 임계값 {resolve_min_score_threshold()}).",
                            HINT_LOWER_THRESHOLD,
                            code="timeline_empty",
                        )
                    emit_progress(self.project_id, "ANALYZE", "콘텐츠 분석 완료", subpercent=100)

                    # 4단계: 클립 위치 지정
                    emit_progress(self.project_id, "HIGHLIGHT", "구간 찾기 시작")

                    # Step 4: 제목 생성
                    if 'step4' in reuse_steps:
                        logger.info('R3: 재사용 Step 4 titles')
                        titled_clips = pipeline_resume.load_json(metadata_dir / 'step4_titles.json')
                    else:
                        logger.info("Step 4 실행: 제목 생성")
                        llm_usage.set_stage("titles")
                        titled_clips = run_step4_title(
                            metadata_dir / "step3_high_score_clips.json",
                            metadata_dir=str(metadata_dir),
                            prompt_files=prompt_files,
                        )
                        pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
                    emit_progress(self.project_id, "HIGHLIGHT", "제목 생성 완료", subpercent=40)
                except Exception as llm_error:
                    if not (clips_only and self._is_local_fallback_eligible(llm_error) and Path(srt_path).is_file()):
                        raise
                    fallback_clips = self._run_local_fallback_slicer(
                        Path(srt_path),
                        Path(video_path),
                        metadata_dir,
                        platform_min_sec=platform_min_sec,
                    )
                    if not fallback_clips:
                        raise
                    logger.warning(
                        'LLM analysis failed on %s (%s); rescued with %d local quick-cut fallback clips',
                        self.project_id,
                        type(llm_error).__name__,
                        len(fallback_clips),
                    )
                    outlines, timeline_data, scored_clips, titled_clips = [], [], fallback_clips, fallback_clips
                    pipeline_resume.write_stamp(metadata_dir, video=video_path, prompt_files=prompt_files)
                    emit_progress(self.project_id, "HIGHLIGHT", "AI 응답에 문제가 있어 빠른 대체 클립을 자동으로 사용합니다", subpercent=40)
            
            if clips_only:
                collections, video_result = [], {}
                emit_progress(self.project_id, "HIGHLIGHT", "구간 찾기 완료", subpercent=100)
            else:
                # Step 5: 주제 클러스터링
                logger.info("Step 5 실행: 주제 클러스터링")
                llm_usage.set_stage("clustering")
                collections = run_step5_clustering(
                    metadata_dir / "step4_titles.json",
                    metadata_dir=str(metadata_dir),
                    prompt_files=prompt_files,
                )
                emit_progress(self.project_id, "HIGHLIGHT", "구간 찾기 완료", subpercent=100)
            
                # 5단계: 영상 내보내기
                emit_progress(self.project_id, "EXPORT", "영상 내보내기 시작")
            
                # Step 6: 영상 자르기
                logger.info("Step 6 실행: 영상 자르기")
                video_result = run_step6_video(
                    metadata_dir / "step4_titles.json",
                    metadata_dir / "step5_collections.json",
                    input_video_path,
                    output_dir=output_dir,
                    clips_dir=str(clips_output_dir),
                    collections_dir=str(collections_output_dir),
                    metadata_dir=str(metadata_dir)
                )
                if titled_clips and not video_result.get("clips_generated"):
                    raise PipelineFailure(
                        "EXPORT",
                        f"영상 자르기에서 만들어진 파일이 없습니다(자를 구간 {len(titled_clips)}개).",
                        HINT_CHECK_FFMPEG,
                    )
                emit_progress(self.project_id, "EXPORT", "영상 내보내기 완료", subpercent=100)
            
            # 6단계: 처리 완료
            emit_progress(self.project_id, "DONE", "처리 완료")
            
            # 데이터를 데이터베이스에 자동 동기화
            try:
                from backend.services.data_sync_service import DataSyncService
                from backend.core.database import SessionLocal
                
                db = SessionLocal()
                try:
                    sync_service = DataSyncService(db)
                    sync_result = sync_service.sync_project_from_filesystem(self.project_id, project_dir)
                    if sync_result.get("success"):
                        logger.info(f"프로젝트 {self.project_id} 데이터 동기화 성공: {sync_result}")
                    else:
                        logger.error(f"프로젝트 {self.project_id} 데이터 동기화 실패: {sync_result}")
                finally:
                    db.close()
            except Exception as e:
                logger.error(f"데이터 동기화 실패: {e}")
            
            logger.info(f"프로젝트 처리 완료: {self.project_id}")
            # Final stamp so the next retry can skip matching steps.
            try:
                pipeline_resume.write_stamp(metadata_dir, video=Path(input_video_path), prompt_files=prompt_files)
            except Exception as error:  # noqa: BLE001
                logger.debug('R3 stamp write skipped: %s', type(error).__name__)
            clip_engine_meta = getattr(self, '_last_clip_engine_meta', None) or {}
            clip_engine = clip_engine_meta.get('clip_engine')
            if clip_engine not in ('v2', 'v1') and isinstance(titled_clips, list) and titled_clips:
                first_clip = titled_clips[0] if isinstance(titled_clips[0], dict) else {}
                clip_engine = 'v2' if isinstance(first_clip.get('editorial_v2'), dict) else 'v1'
            fallback_to_v1 = bool(clip_engine_meta.get('fallback_to_v1', False))
            return {
                "status": "succeeded",
                "project_id": self.project_id,
                "task_id": self.task_id,
                "resumed_from": resumed_from,
                **({"clip_engine": clip_engine, "fallback_to_v1": fallback_to_v1} if clip_engine in ('v2', 'v1') else {}),
                "result": {
                    "outlines": outlines,
                    "timeline": timeline_data,
                    "scored_clips": scored_clips,
                    "titled_clips": titled_clips,
                    "collections": collections,
                    "video_result": video_result,
                    "resumed_from": resumed_from,
                    **({"clip_engine": clip_engine, "fallback_to_v1": fallback_to_v1} if clip_engine in ('v2', 'v1') else {}),
                }
            }
            
        except (ProjectDeleted, JobStopped, ServiceRestarted):
            raise  # The enclosing Studio job owns the stopped/deleted outcome.
        except JobDurationExceeded as error:
            # The wall-clock cap is a timeout the user can retry. The sentence is ours.
            message = str(error)
            failed = {
                "status": "failed",
                "project_id": self.project_id,
                "task_id": self.task_id,
                "stage": "ANALYZE",
                "error": message,
                "message": message,
                "error_code": "job_budget",
            }
            _carry_attribution(failed, error)
            return failed
        except PipelineFailure as e:
            # 명확한 실패: 단계와 다음 단계 안내를 담아 프런트엔드 실패 상태 / 앱 내 피드백에 그대로 표시
            error_msg = e.user_message()
            logger.error(f"파이프라인이 {e.stage} 단계에서 실패: {error_msg}")
            emit_progress(self.project_id, e.stage, f"처리 실패: {error_msg}")
            failed = {
                "status": "failed",
                "project_id": self.project_id,
                "task_id": self.task_id,
                "stage": e.stage,
                "error": error_msg,
                "message": error_msg,
            }
            if 'resumed_from' in locals():
                failed['resumed_from'] = resumed_from
            if e.code:
                failed["error_code"] = e.code
            # 결과는 일반 dict(Studio가 process_video_pipeline.apply().get()으로 받음)이므로 예외 체인이 여기서 끊김:
            # 업스트림 HTTP 상태 코드를 기록해 두고, jobs.run_content가 이를 다시 PipelineFailure로 가져감(RC156 Win QA #1).
            status = http_status_of(e)
            if status is not None:
                failed["http_status"] = status
            # the chain still exists HERE; the one snapshot is built now and travels in the dict
            # whole (run_content restores it, the store writes it as is; nothing downstream re-judges).
            _carry_attribution(failed, e)
            upstream = getattr(e, "upstream_error_type", "") or (failed.get("attribution") or {}).get("upstream_error_type")
            if upstream:
                failed["upstream_error_type"] = upstream
            # Axe 5: 401/402/429 failures write a pause checkpoint so SRT & step artifacts survive key/provider swap.
            pause_reason = (e.code or upstream or '').strip().lower()
            if not pause_reason and status in (401, 402, 429):
                pause_reason = {401: 'invalid_key', 402: 'insufficient_quota', 429: 'rate_limited'}[status]
            if 'metadata_dir' in locals() and pause_reason in pipeline_resume.PAUSE_ERROR_CODES:
                try:
                    pipeline_resume.write_pause_checkpoint(metadata_dir, pause_reason)
                    failed['resumable_pause'] = True
                except Exception:  # noqa: BLE001
                    pass
            return failed
        except Exception as e:
            error_msg = f"파이프라인 처리 실패: {str(e)}"
            logger.exception(error_msg)
            
            # 실패 상태 전송
            emit_progress(self.project_id, "DONE", f"처리 실패: {error_msg}")

            failed = {
                "status": "failed",
                "project_id": self.project_id,
                "task_id": self.task_id,
                "error": error_msg,
                "message": error_msg,
            }
            status = http_status_of(e)
            if status is not None:
                failed["http_status"] = status
            # the chain still exists HERE; the one snapshot is built now and travels in the dict
            # whole (run_content restores it, the store writes it as is; nothing downstream re-judges).
            _carry_attribution(failed, e)
            return failed


def create_simple_pipeline_adapter(project_id: str, task_id: str) -> SimplePipelineAdapter:
    """간소화된 파이프라인 어댑터 인스턴스 생성"""
    return SimplePipelineAdapter(project_id, task_id)

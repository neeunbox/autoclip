"""Cloud & custom HTTP ASR engine implementations (OpenAI/Azure/Google/Aliyun/Custom)."""
import base64
import logging
from pathlib import Path
from typing import Callable, Dict

import requests

from backend.utils.speech_parts.types_and_audio import (
    LanguageCode,
    SpeechRecognitionConfig,
    SpeechRecognitionError,
    SpeechRecognitionMethod,
)

logger = logging.getLogger("backend.utils.speech_recognizer")


def generate_subtitle_openai_api(
    available_methods: Dict[SpeechRecognitionMethod, bool],
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
) -> Path:
    """OpenAI API로 자막을 생성합니다"""
    if not available_methods[SpeechRecognitionMethod.OPENAI_API]:
        raise SpeechRecognitionError("OpenAI API를 사용할 수 없습니다. OPENAI_API_KEY 환경 변수를 설정하세요")
    try:
        logger.info(f"OpenAI API로 자막 생성을 시작합니다: {video_path}")
        raise SpeechRecognitionError("OpenAI API 기능은 아직 구현되지 않았습니다. 로컬 Whisper를 사용해 주세요")
    except Exception as e:
        error_msg = f"OpenAI API로 자막을 생성하는 중 오류가 발생했습니다: {e}"
        logger.error(error_msg)
        raise SpeechRecognitionError(error_msg)


def generate_subtitle_azure_speech(
    available_methods: Dict[SpeechRecognitionMethod, bool],
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
) -> Path:
    """Azure Speech Services로 자막을 생성합니다"""
    if not available_methods[SpeechRecognitionMethod.AZURE_SPEECH]:
        raise SpeechRecognitionError("Azure Speech Services를 사용할 수 없습니다. AZURE_SPEECH_KEY와 AZURE_SPEECH_REGION 환경 변수를 설정해 주세요")
    try:
        logger.info(f"Azure Speech Services로 자막 생성을 시작합니다: {video_path}")
        raise SpeechRecognitionError("Azure Speech Services 기능은 아직 구현되지 않았습니다. 로컬 Whisper를 사용해 주세요")
    except Exception as e:
        error_msg = f"Azure Speech Services로 자막을 생성하는 중 오류가 발생했습니다: {e}"
        logger.error(error_msg)
        raise SpeechRecognitionError(error_msg)


def generate_subtitle_google_speech(
    available_methods: Dict[SpeechRecognitionMethod, bool],
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
) -> Path:
    """Google Speech-to-Text로 자막을 생성합니다"""
    if not available_methods[SpeechRecognitionMethod.GOOGLE_SPEECH]:
        raise SpeechRecognitionError("Google Speech-to-Text를 사용할 수 없습니다. GOOGLE_APPLICATION_CREDENTIALS 또는 GOOGLE_SPEECH_API_KEY 환경 변수를 설정해 주세요")
    try:
        logger.info(f"Google Speech-to-Text로 자막 생성을 시작합니다: {video_path}")
        raise SpeechRecognitionError("Google Speech-to-Text 기능은 아직 구현되지 않았습니다. 로컬 Whisper를 사용해 주세요")
    except Exception as e:
        error_msg = f"Google Speech-to-Text로 자막을 생성하는 중 오류가 발생했습니다: {e}"
        logger.error(error_msg)
        raise SpeechRecognitionError(error_msg)


def generate_subtitle_aliyun_speech(
    available_methods: Dict[SpeechRecognitionMethod, bool],
    extract_audio: Callable[[Path, Path], Path],
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
) -> Path:
    """알리바바 클라우드 음성 인식으로 자막을 생성합니다"""
    if not available_methods[SpeechRecognitionMethod.ALIYUN_SPEECH]:
        raise SpeechRecognitionError("알리바바 클라우드 음성 인식을 사용할 수 없습니다. API Key를 설정하세요")
    try:
        logger.info(f"알리바바 클라우드 음성 인식으로 자막 생성을 시작합니다: {video_path}")
        if not video_path.exists():
            raise SpeechRecognitionError(f"동영상 파일이 존재하지 않습니다: {video_path}")
        audio_path = extract_audio(video_path, output_path.parent)
        with open(audio_path, "rb") as audio_file:
            audio_data = base64.b64encode(audio_file.read()).decode("utf-8")
        request_data = {
            "model": "qwen3-asr-flash",
            "input": {"audio": f"data:audio/wav;base64,{audio_data}"},
            "parameters": {
                "format": "srt",
                "enable_timestamps": config.enable_timestamps,
                "enable_punctuation": config.enable_punctuation,
            },
        }
        headers = {
            "Authorization": f"Bearer {config.aliyun_access_key}",
            "Content-Type": "application/json",
        }
        response = requests.post(
            "https://dashscope.aliyuncs.com/api/v1/services/aigc/audio/asr",
            headers=headers,
            json=request_data,
            timeout=config.timeout if config.timeout > 0 else 300,
        )
        if response.status_code == 200:
            result = response.json()
            if result.get("output", {}).get("text"):
                subtitle_content = result["output"]["text"]
                with open(output_path, "w", encoding="utf-8") as f:
                    f.write(subtitle_content)
                logger.info(f"알리바바 클라우드 음성 인식 자막 생성 성공: {output_path}")
                return output_path
            raise SpeechRecognitionError("알리바바 클라우드 음성 인식이 빈 결과를 반환했습니다")
        error_detail = (
            response.json().get("message", "알 수 없는 오류")
            if response.headers.get("content-type", "").startswith("application/json")
            else response.text
        )
        raise SpeechRecognitionError(f"알리바바 클라우드 음성 인식 API 호출 실패: {response.status_code} - {error_detail}")
    except Exception as e:
        error_msg = f"알리바바 클라우드 음성 인식으로 자막을 생성하는 중 오류가 발생했습니다: {e}"
        logger.error(error_msg)
        raise SpeechRecognitionError(error_msg)


def generate_subtitle_custom_api(
    extract_audio: Callable[[Path, Path], Path],
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
) -> Path:
    """사용자 정의 API로 자막을 생성합니다"""
    if not config.custom_api_url or not config.custom_api_key:
        raise SpeechRecognitionError("사용자 정의 API 설정이 완전하지 않습니다. custom_api_url과 custom_api_key를 설정해 주세요")
    try:
        logger.info(f"사용자 정의 API로 자막 생성을 시작합니다: {video_path}")
        if not video_path.exists():
            raise SpeechRecognitionError(f"동영상 파일이 존재하지 않습니다: {video_path}")
        audio_path = extract_audio(video_path, output_path.parent)
        headers = {
            "Authorization": f"Bearer {config.custom_api_key}",
            "Content-Type": "audio/wav",
        }
        with open(audio_path, "rb") as audio_file:
            files = {"audio": audio_file}
            data = {
                "language": config.language.value if config.language != LanguageCode.AUTO else "auto",
                "format": config.output_format,
            }
            response = requests.post(
                f"{config.custom_api_url}/transcribe",
                headers=headers,
                files=files,
                data=data,
                timeout=config.timeout if config.timeout > 0 else 300,
            )
        if response.status_code == 200:
            subtitle_content = response.text
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(subtitle_content)
            logger.info(f"사용자 정의 API 자막 생성 성공: {output_path}")
            return output_path
        raise SpeechRecognitionError(f"사용자 정의 API 호출 실패: {response.status_code} - {response.text}")
    except Exception as e:
        error_msg = f"사용자 정의 API로 자막을 생성하는 중 오류가 발생했습니다: {e}"
        logger.error(error_msg)
        raise SpeechRecognitionError(error_msg)

"""Step 3 scoring contract; provider selection remains with LLMClient by default."""
from __future__ import annotations

from typing import Any, Dict, List, Protocol, Sequence, TypedDict


class ScoreResult(TypedDict, total=False):
    id: str
    outline: str
    final_score: float
    recommend_reason: str


class ScoringBackend(Protocol):
    """Evaluate clips identified by id/outline, returning final_score and reason.

    Input includes transcript, content and absolute start/end times. Return a
    JSON-compatible list; scores use 0–1. Missing/invalid results are handled by
    the pipeline's alignment and fallback guards. Implementations must retain
    clip identifiers; they do not select, reorder or cut the source video.
    """

    def score(self, clips: Sequence[Dict[str, Any]]) -> List[ScoreResult]: ...


SCORING_CONTRACT = '''

## 이번 채점 출력 계약(위의 입력/출력 예시보다 우선)
당신의 임무는 transcript 원문, content, outline을 근거로 각 클립의 콘텐츠 가치를 평가하는 것입니다.
JSON 배열을 반환하며, 입력 클립마다 객체 하나가 대응하고 원래 id와 outline을 유지합니다.
[{"id":"원래 id","outline":"원래 outline","final_score":0.8,"recommend_reason":"원문에 근거한 짧은 이유"}]
final_score는 0 이상 1 이하의 유한한 수여야 합니다. 내용상 근거가 부족하면 높은 점수를 지어내지 마세요.
id와 추천 이유만 담은 딕셔너리를 반환하지 말고, 점수를 생략하지 말며, id나 outline을 바꾸지 마세요.
모든 텍스트 값은 한국어로 작성합니다.
'''


class LLMScoringBackend:
    """Current LLM scoring with a consistent schema for every category prompt."""

    def __init__(self, client: Any, prompt: str):
        self.client = client
        self.prompt = prompt + SCORING_CONTRACT

    def score(self, clips: Sequence[Dict[str, Any]]) -> List[ScoreResult]:
        response = self.client.call_with_retry(self.prompt, list(clips))
        results = self.client.parse_json_response(response)
        return results if isinstance(results, list) else []

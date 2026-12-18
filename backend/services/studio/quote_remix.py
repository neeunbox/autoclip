"""Optional text-model suggestions for a Studio edit. No draft writes or model-authored cuts."""
from math import floor

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from backend.core.failure_attribution import ModelResponseInvalid
from backend.services.studio import intelligence

_PROMPT = """당신은 인터뷰에서 사용자 주제에 가장 잘 맞는 원문 발언을 골라내는 일을 맡았습니다. 모든 문장의 순서를 매기는 것이 아닙니다. 가장 관련 있는 1~2문장만 고르고, 주제가 없으면 핵심 주장을 가장 잘 드러내는 몇 문장을 고르세요. 필요한 맥락을 보충해 문맥을 왜곡하지 않도록 하세요.
locked=true인 문장은 모두 유지해야 하며, 첫 번째 잠금 문장으로 시작하세요. 총 길이는 limit초를 넘지 않아야 하고, 0은 길이 제한 없음입니다.
출력 형식 {"order":[정수 번호,정수 번호],"reason":"짧은 이유 한 문장(한국어)"}. 번호는 number에서 가져와야 하고, 재생 순서대로이며 중복이 없어야 합니다. 시간, 원문, 다른 필드는 출력하지 마세요."""


class QuoteCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, str_strip_whitespace=True)
    number: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=1000)
    duration: float = Field(gt=0)
    locked: bool = False


class QuoteRemixRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    topic: str = Field(default="", max_length=300)
    limit: int
    quotes: list[QuoteCandidate] = Field(min_length=1, max_length=120)

    @property
    def budget(self) -> float:
        # Match the editor: duration already rounds up to whole frames. Reserve
        # another 1/24 s for the output.
        return self.limit - 1 / 24 if self.limit else 0

    @model_validator(mode="after")
    def check_selection(self):
        if self.limit not in (0, 15, 30, 60):
            raise ValueError("지원되는 재편집 길이를 사용해 주세요")
        if len({q.number for q in self.quotes}) != len(self.quotes):
            raise ValueError("원문 발언 번호는 중복될 수 없습니다")
        locked = [q for q in self.quotes if q.locked]
        minimum = sum(q.duration for q in locked) or min(q.duration for q in self.quotes)
        if len(locked) > 30 or (self.limit and minimum > self.budget + 1e-6):
            raise ValueError("원문 발언이 목표 길이에 들어가지 않거나 구간 수 상한을 넘습니다. 조정한 뒤 다시 시도해 주세요")
        return self


class QuoteRemixSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    order: list[int] = Field(min_length=1, max_length=30)
    reason: str = Field(default="", max_length=300)


def suggest(body: QuoteRemixRequest) -> QuoteRemixSuggestion:
    # A concise ceiling in milliseconds is easier for the model to follow.
    payload = body.model_dump()
    payload["limit"] = floor(body.budget * 1000) / 1000
    for quote in payload["quotes"]:
        quote["duration"] = round(quote["duration"], 3)
    # The editor only discloses the configured text connection for these captions.
    reply = intelligence.text_json(_PROMPT, payload, allow_backup_connections=False)
    try:
        suggestion = QuoteRemixSuggestion.model_validate(reply)
    except ValidationError:
        raise ModelResponseInvalid("원문 발언 재편집 안의 형식이 올바르지 않습니다. 다시 시도해 주세요") from None

    quotes = {q.number: q for q in body.quotes}
    selected = set(suggestion.order)
    if (
        len(selected) != len(suggestion.order)
        or not selected.issubset(quotes)
        or any(q.locked and q.number not in selected for q in body.quotes)
        or (body.limit and sum(quotes[n].duration for n in selected) > body.budget + 1e-6)
    ):
        raise ModelResponseInvalid("원문 발언 재편집 안이 선택한 내용 또는 목표 길이와 맞지 않습니다. 다시 시도해 주세요")
    return suggestion

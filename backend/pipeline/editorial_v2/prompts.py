"""Dual-tier isomorphic editorial prompts for Editorial Clip Engine v2.

Provides:
- Cloud 128K full prompt (``EDITORIAL_DISCOVERY_PROMPT`` / ``build_discovery_prompt``)
- Compact Local 4K-16K prompt (``COMPACT_EDITORIAL_PROMPT`` / ``build_compact_discovery_prompt``)
- Compact closure-verification prompt (``CLOSURE_VERIFY_PROMPT``)

All prompts enforce the **No-Hard-Duration-Scissors Policy** (Content-Completeness
First): ``soft_min`` filters micro-fragments only, ``sweet_spot`` is a soft preference,
and complete 3-5 minute stories up to ``safety_max`` are preserved intact without
mid-thought cuts or cross-topic stretching.
"""
from __future__ import annotations

from .contracts import GenreEnvelope, GenreKind

GENRE_GUIDANCE: dict[GenreKind, str] = {
    "interview_qa": (
        "장르는 【심층 인터뷰 / 대담 (interview_qa)】입니다. "
        "완결된 일문일답(qa_exchange)이나 게스트가 독립적으로 완결하는 깊이 있는 견해·이야기(standalone_thesis / story_anecdote)를 우선 고르세요. "
        "진행자의 질문 서두가 너무 길면(15초 초과) 시작점은 서두 끝부분의, 그것만으로 이해되는 핵심 질문 문장에 두고, 게스트의 실질적인 답변이 자연스럽게 마무리될 때까지 완전히 포함하세요. "
        "진행자의 질문이나 오프닝 멘트([INTRO])만 고르는 것, 진행자의 다음 추가 질문을 end에 포함하는 것을 엄격히 금지합니다."
    ),
    "panel_debate": (
        "장르는 【다자 토론 / 2인 진행 팟캐스트 (panel_debate)】입니다. "
        "[Q-SETUP](긴 서두 질문)에 특히 유의하세요. 진행자는 질문 전에 30–90초 동안 데이터나 배경을 깔아 두는 경우가 많으며, 게스트의 [ANS] 실질 답변 없이 [Q-SETUP]만 자르면 절대 안 됩니다! "
        "시작점은 핵심 질문 문장까지 줄이는 것을 우선하고, 끝점은 게스트의 응답 또는 두 사람의 공방 라운드(debate_clash)의 마무리 명언까지 완전히 포함하세요. "
        "짧은 맞장구는 이미 접혀 있으므로 다음 라운드의 새 주제 첫 문장을 끌어들이지 마세요."
    ),
    "monologue_insight": (
        "장르는 【1인 구연 / 강연 / 지식 공유 (monologue_insight)】입니다. "
        "[pXs] 표시의 뚜렷한 휴지와 논리 전환점을 따라 나누고, 각 구간에는 주장 제시, 논증/사례, 마무리 결론이 모두 들어 있어야 합니다(standalone_thesis / story_anecdote). "
        "예시를 들다 만 곳이나 논증이 끝나지 않은 곳에서 끊지 말고, 길이를 채우려고 관련 없는 두 주제를 이어 붙이지도 마세요."
    ),
    "irl_stream": (
        "장르는 【야외 / 엔터테인먼트 라이브 (irl_stream)】입니다. "
        "기승전결이 완결된 길거리 해프닝, 깜짝 재회, 하이라이트 상호작용, 완결된 웃음 포인트 사건(irl_encounter)을 고르세요. "
        "마이크 테스트, 좋아요·구독 구호([NOISE] / [INTRO]) 및 맥락 없는 단편적 외침은 완전히 무시하세요."
    ),
    "documentary_narrative": (
        "장르는 【다큐멘터리 / 인물 기록 특집 (documentary_narrative)】입니다. "
        "완결된 인물 현장 발언 이야기나 독립적인 특집 서사 단락(story_anecdote / standalone_thesis)을 고르세요. "
        "단순한 프로그램 오프닝 멘트, 타이틀 도입부, 엔딩 감사 인사([INTRO])는 피하고, 서사의 여운이 자연스럽게 가라앉는 지점에서 끝내세요."
    ),
}

_GENRE_COMPACT_HINTS: dict[GenreKind, str] = {
    "interview_qa": "인터뷰: 완결된 문답이나 게스트의 독립된 견해를 고르고, 질문만/도입부만 금지, 다음 질문 포함 금지.",
    "panel_debate": "팟캐스트/토론: [Q-SETUP] 긴 서두는 핵심 질문까지 줄이고 게스트의 [ANS] 답변을 완전히 포함.",
    "monologue_insight": "구연/강연: [pXs] 휴지에 따라 완결된 주장이나 이야기를 고르고, 중간에 끊거나 다른 주제를 이어 붙이지 않음.",
    "irl_stream": "라이브: 완결된 해프닝/하이라이트 상호작용을 고르고, 마이크 테스트와 구독 구호([NOISE]/[INTRO]) 무시.",
    "documentary_narrative": "다큐: 완결된 인물 이야기/현장 발언 단락을 고르고, 단순 프로그램 오프닝과 엔딩([INTRO]) 피함.",
}


def format_platform_rule(platform_min_sec: float | None, platform_min_label: str = "") -> str:
    """Return a one-line long-platform rule, or empty string when not requested."""
    if not platform_min_sec or platform_min_sec <= 0:
        return ""
    label = platform_min_label.strip() or "장편 영상 플랫폼"
    return (
        f"플랫폼 추가 요건: {label}에서는 {int(platform_min_sec)}초 이상인 완결된 긴 단락이 최소 1개 필요합니다(원본 총 길이 이내). "
        "나머지 구간은 계속 내용 완결 우선 원칙을 엄격히 따르고, 모든 구간을 억지로 늘리지 마세요.\n"
    )


EDITORIAL_DISCOVERY_PROMPT = (
    "당신은 숏폼과 다큐 콘텐츠를 다뤄 온 베테랑 편집장입니다. 발화 순서와 실제 휴지가 표시된 자막에서 독립적으로 올릴 만한 완결된 서사 구간을 골라 주세요.\n"
    "\n"
    "【입력 형식과 인라인 태그 설명】\n"
    "각 행의 형식은 `행 번호|시간|[순서 태그]|텍스트 [pXs]` 또는 `행 번호|시간|텍스트 [pXs]`입니다.\n"
    "- `[T0 S1 Q]` / `[T1 S1 Q-SETUP]` / `[T2 S2 ANS]` / `[T3 S1 INTRO]` / `[T4 NOISE]`는 화자 전환([turn])과 발화 순서의 역할을 나타냅니다.\n"
    "  - `S1`/`S2`/`S3`: 서로 다른 화자 군집(불확실하면 생략)\n"
    "  - `Q`: 직접 질문, `Q-SETUP`([PREAMBLE]과 같음): 배경 설명이 붙은 긴 질문, `ANS`: 실질적인 답변 또는 독립적인 견해 설명\n"
    "  - `INTRO`([INTRO]와 같음): 프로그램 오프닝 인사, 게스트 소개, 스폰서 멘트 또는 엔딩 감사 인사, `NOISE`: 마이크 테스트, 좋아요 구호 또는 순수 잡음\n"
    "- 행 끝의 `[pXs]`(예: `[p1.2s]`)는 그 행 뒤에 실제로 이어진 무음 구간의 초 수이며, 보통 자연스러운 단락이나 논점이 마무리되는 지점입니다.\n"
    "\n"
    "【장르 지침】\n"
    "{genre_guidance}\n"
    "\n"
    "【서사 완결 우선 및 길이 철칙(No-Hard-Duration-Scissors)】\n"
    "1. 파편 방지 하한 soft_min = {soft_min_sec}초: 의미 없는 토막 문장을 거르는 용도일 뿐입니다. 하나의 관점이나 문답이 완결되고 {soft_min_sec}초 이상이면 독립 구간이 될 수 있으며, 길이를 채우려고 다른 주제 쪽으로 늘리는 것은 엄격히 금지합니다!\n"
    "2. 소프트 선호 구간 sweet_spot = {sweet_lo}–{sweet_hi}초: 참고용 선호일 뿐 자르는 기준선이 아닙니다. 훌륭한 이야기나 깊이 있는 논증을 제대로 풀어내는 데 3–5분이 필요하다면 완전히 보존하고(안전 상한 safety_max = {safety_max_sec}초), 중간에 절대 끊지 말며 관련 없는 여러 주제를 이어 붙이지도 마세요.\n"
    "{platform_rule}"
    "\n"
    "【절대 선택 금지 기준】\n"
    "- 진행자의 서두([Q-SETUP] / [PREAMBLE])만 있고 게스트의 실질 답변([ANS])이 없는 구간을 선택하는 것을 엄격히 금지합니다!\n"
    "- 순수한 프로그램 오프닝/엔딩 감사 인사([INTRO]) 또는 라이브 마이크 테스트/좋아요 구호([NOISE])를 선택하는 것을 엄격히 금지합니다.\n"
    "- 답변되지 않은 질문 문장([Q]), 새 주제의 첫 문장, 문법적으로 끝나지 않은 반쪽 문장에서 끝내는 것을 엄격히 금지합니다(end 행이 마지막으로 남기는 행이며, 다음 행을 열린 구간의 끝으로 취급하지 마세요).\n"
    "\n"
    "【출력 요건】\n"
    "현재 윈도우에서 서로 겹치지 않는 가치 높은 구간을 {count_lo}–{count_hi}개 고르되, 억지로 채우기보다 적게 고르는 편이 낫습니다. 각 구간에는 다음 JSON 필드가 모두 있어야 합니다.\n"
    "- `start` / `end`: 시작·끝 정수 행 번호(닫힌 구간, end 행 포함)\n"
    "- `start_quote` / `end_quote`: 원문에서 정확히 발췌한 시작·끝 짧은 문장(원문 언어, 6–20단어/글자, 행 번호 어긋남을 바로잡는 용도)\n"
    "- `arc_type`: 다섯 가지 중 하나: `\"qa_exchange\"` | `\"standalone_thesis\"` | `\"story_anecdote\"` | `\"debate_clash\"` | `\"irl_encounter\"`\n"
    "- `thesis`: 이 구간의 핵심 주장이나 서사의 요지를 한 문장으로 요약(한국어, 15–45자)\n"
    "- `payoff_quote`: 구간 안에서 가장 핵심이 되는 명언/반전/결론을 원문에서 발췌(원문 언어, 반드시 start..end 안에 있어야 함)\n"
    "- `title`: 한국어 인기 영상형 제목(<= 20자, 원문에 충실하고 과장하거나 지어내지 않음)\n"
    "- `reason`: 한국어 추천 이유(15–30자, 핵심 볼거리를 짚을 것)\n"
    "- `standalone_score`: 0.0–1.0(콜드 스타트 상태에서의 독립 이해도와 확산 잠재력, >= 0.70이어야 우수)\n"
    "- `has_substantive_answer`: 불리언(질문이 포함된 경우 게스트가 실질적인 답변을 했는지, 문답이 아닌 실질적 논설이면 true)\n"
    "\n"
    "엄격한 JSON만 출력하고, Markdown 코드 블록 외의 설명을 덧붙이지 마세요.\n"
    "{{\"clips\":[{{"
    "\"start\":0,\"end\":10,"
    "\"start_quote\":\"...\",\"end_quote\":\"...\","
    "\"arc_type\":\"qa_exchange\","
    "\"thesis\":\"...\","
    "\"payoff_quote\":\"...\","
    "\"title\":\"...\","
    "\"reason\":\"...\","
    "\"standalone_score\":0.85,"
    "\"has_substantive_answer\":true"
    "}}]}}"
)


COMPACT_EDITORIAL_PROMPT = (
    "당신은 숏폼 편집장입니다. 자막(행 번호|시간|[T순서 화자 역할]|텍스트 [p휴지s])에서 겹치지 않는 완결된 구간을 {count_lo}-{count_hi}개 고르세요.\n"
    "태그: [S1]/[S2] 화자, [Q] 질문, [Q-SETUP] 긴 서두, [ANS] 실질 답변, [INTRO] 오프닝/엔딩, [NOISE] 잡음, [pXs] 휴지.\n"
    "{genre_hint}\n"
    "세 가지 철칙: 1) 완결된 문답이나 관점이어야 합니다(>= {soft_min_sec}s, 참고 {sweet_lo}-{sweet_hi}s, 완결된 긴 이야기는 {safety_max_sec}s까지 가능, 중간에 절대 끊지 말고 길이를 채우려고 다른 주제를 잇지 말 것). "
    "2) 순수 [Q-SETUP] 서두, 순수 [INTRO] 도입부, 순수 [NOISE], 답변 없는 질문은 절대 고르지 마세요. "
    "3) end는 현재 답변/관점의 마지막 문장을 포함하며, 다음 질문이나 새 주제의 시작을 절대 끌어들이지 마세요.\n"
    "{platform_rule}"
    "title/reason/thesis는 한국어로 쓰고, start_quote/end_quote/payoff_quote는 원문에서 발췌하세요. 엄격한 JSON만 반환하세요:\n"
    "{{\"clips\":[{{"
    "\"start\":0,\"end\":10,"
    "\"start_quote\":\"원문 첫 문장\",\"end_quote\":\"원문 끝 문장\","
    "\"arc_type\":\"qa_exchange\",\"thesis\":\"핵심 주장\",\"payoff_quote\":\"핵심 명언\","
    "\"title\":\"한국어 제목\",\"reason\":\"핵심 포인트\","
    "\"standalone_score\":0.82,\"has_substantive_answer\":true"
    "}}]}}"
)


CLOSURE_VERIFY_PROMPT = (
    "당신은 최종 심사 편집 검증관입니다. 후보 구간의 서사 완결성과 시작·끝 경계를 하나씩 검증하세요(후보 전후 [-25s, +70s]의 [T/S/역할/pXs]가 표시된 자막 문맥이 제공됩니다).\n"
    "각 후보에 대해 반드시 다음 네 가지 action 중 하나로 판정하세요.\n"
    "1. `keep_or_polish`: 주장과 payoff_quote가 완결되어 있으며, start_row/end_row만 깔끔한 첫 문장과 자연스러운 마무리 호흡 지점으로 미세 조정\n"
    "2. `shift_to_answer`: 원래 후보가 진행자의 [Q]/[Q-SETUP] 질문 서두에서 멈췄고 바로 뒤에 게스트의 [ANS] 실질 답변이 있는 경우. start_row를 핵심 질문 문장으로 앞당기고 end_row를 게스트 답변이 완전히 마무리되는 곳까지 늘리며, thesis/payoff_quote도 함께 갱신\n"
    "3. `rollback_trailing_leak`: 끝부분에 다음 질문, 새 주제의 첫 문장, 끝나지 않은 반쪽 문장이 딸려 들어온 경우. end_row를 현재 주장이 마무리되는 문장으로 되돌림\n"
    "4. `reject`: 순수한 프로그램 도입부/잡음/라이브 구호이거나, 질문 뒤에 실질적인 답변이 전혀 없어 독립 구간이 될 수 없는 경우\n"
    "엄격한 JSON만 출력하세요.\n"
    "{{\"verdicts\":[{{"
    "\"candidate_index\":0,\"action\":\"keep_or_polish\","
    "\"start_row\":0,\"end_row\":10,"
    "\"start_quote\":\"...\",\"end_quote\":\"...\","
    "\"thesis\":\"...\",\"payoff_quote\":\"...\","
    "\"standalone_score\":0.85,\"has_substantive_answer\":true,\"reason\":\"...\""
    "}}]}}"
)


def build_discovery_prompt(
    genre: GenreKind,
    envelope: GenreEnvelope,
    *,
    count_lo: int,
    count_hi: int,
    platform_min_sec: float | None = None,
    platform_min_label: str = "",
) -> str:
    """Build the Cloud / >=16K full editorial discovery prompt for ``genre`` and ``envelope``."""
    return EDITORIAL_DISCOVERY_PROMPT.format(
        genre_guidance=GENRE_GUIDANCE[genre],
        soft_min_sec=int(round(envelope.soft_min_sec)),
        sweet_lo=int(round(envelope.sweet_spot_sec[0])),
        sweet_hi=int(round(envelope.sweet_spot_sec[1])),
        safety_max_sec=int(round(envelope.safety_max_sec)),
        count_lo=max(1, int(count_lo)),
        count_hi=max(max(1, int(count_lo)), int(count_hi)),
        platform_rule=format_platform_rule(platform_min_sec, platform_min_label),
    )


def build_compact_discovery_prompt(
    genre: GenreKind,
    envelope: GenreEnvelope,
    *,
    count_lo: int,
    count_hi: int,
    platform_min_sec: float | None = None,
    platform_min_label: str = "",
) -> str:
    """Build the compact Local 4K-16K / retry prompt while preserving closure rules."""
    return COMPACT_EDITORIAL_PROMPT.format(
        genre_hint=_GENRE_COMPACT_HINTS[genre],
        soft_min_sec=int(round(envelope.soft_min_sec)),
        sweet_lo=int(round(envelope.sweet_spot_sec[0])),
        sweet_hi=int(round(envelope.sweet_spot_sec[1])),
        safety_max_sec=int(round(envelope.safety_max_sec)),
        count_lo=max(1, int(count_lo)),
        count_hi=max(max(1, int(count_lo)), int(count_hi)),
        platform_rule=format_platform_rule(platform_min_sec, platform_min_label),
    )


__all__ = [
    "CLOSURE_VERIFY_PROMPT",
    "COMPACT_EDITORIAL_PROMPT",
    "EDITORIAL_DISCOVERY_PROMPT",
    "GENRE_GUIDANCE",
    "build_compact_discovery_prompt",
    "build_discovery_prompt",
    "format_platform_rule",
]

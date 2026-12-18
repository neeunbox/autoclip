"""Text-only promotional drafts grounded in existing subtitle selections."""
from backend.core.failure_codes import UserFacingError
from backend.core.failure_attribution import ModelResponseInvalid  
import uuid
from pydantic import BaseModel, ConfigDict, Field
from backend.services.studio import intelligence
from backend.services.studio.models import Draft
from backend.services.studio.subtitle_highlights import make_highlights
from backend.services.publish_export import _load_srt_entries
from backend.pipeline.quality import to_seconds


class PromoChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    candidate: int = Field(ge=0, le=5)
    title: str = Field(min_length=1, max_length=200)
    hook: str = Field(min_length=1, max_length=120)


class PromoResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    drafts: list[PromoChoice] = Field(min_length=1, max_length=3)


def make_promos(project_id, clips, preferences, source_duration, instruction=''):
    candidates = make_highlights(clips, preferences, source_duration)
    entries = _load_srt_entries(project_id)
    evidence = []
    for i, draft in enumerate(candidates):
        scene = draft['scenes'][0]
        # A title alone is insufficient evidence for promotional claims.
        texts = [str(e.get('text', '')) for e in entries
                 if to_seconds(e['start_time']) < scene['end']
                 and to_seconds(e['end_time']) > scene['start']]
        transcript = '\n'.join(texts).strip()[:1500]
        if transcript:
            evidence.append({'candidate': i, 'transcript': transcript})
    if not evidence:
        raise UserFacingError('프로모션 초안에는 사용 가능한 자막 근거가 필요합니다. 자막을 확인한 뒤 다시 시도해 주세요. 원본 소스는 보존되었습니다')
    answer = intelligence.text_json(
        '자막 근거를 바탕으로 공유·홍보에 적합한 완결된 클립을 골라 초안 1~3개를 출력하세요. '
        '{"drafts":[{"candidate":0,"title":"제목","hook":"짧은 도입 문구"}]} 형식으로 반환하세요. '
        'candidate는 입력 번호만 고를 수 있습니다. 가능한 한 서로 다른 주제를 고르고, 개수를 채우려고 같은 클립을 반복하지 마세요. '
        '제목과 도입 문구는 자막의 사실에 근거해야 하며, 플레이 방식·가격·약속·승패·광고 효과를 지어내지 마세요. '
        '이것들은 사람이 검토해야 하는 홍보 초안이며 검증된 광고가 아닙니다. 샷의 시작·끝 범위를 바꾸지 마세요.',
        {'candidates': evidence, 'language': preferences.language, 'instruction': instruction[:1000]})
    try:
        response = PromoResponse.model_validate(answer)
    except ValueError:  # the model's answer failed the schema
        raise ModelResponseInvalid('프로모션 안의 형식이 올바르지 않습니다. 다시 시도해 주세요. 원본 초안은 보존되었습니다') from None
    valid = {e['candidate'] for e in evidence}
    if any(choice.candidate not in valid for choice in response.drafts):
        raise ModelResponseInvalid('프로모션 안이 올바르지 않은 구간을 참조했습니다. 다시 시도해 주세요. 원본 초안은 보존되었습니다')
    output = []
    seen = set()
    for choice in response.drafts:
        if choice.candidate in seen:
            continue
        seen.add(choice.candidate)
        if not choice.title.strip() or not choice.hook.strip():
            raise ModelResponseInvalid('프로모션 문구가 비어 있습니다. 다시 시도해 주세요. 원본 초안은 보존되었습니다')
        output.append(Draft.model_validate({**candidates[choice.candidate],
            'id': uuid.uuid4().hex, 'title': choice.title.strip(), 'hook': choice.hook.strip(),
            'origin': 'subtitle-promo', 'title_style': 'comic', 'title_template_version': 6}).model_dump())
    return output

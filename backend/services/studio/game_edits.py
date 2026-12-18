"""Turn reviewed game moments into publishable edits, keeping the original shots for reuse."""
import json
from pathlib import Path

from backend.core.failure_attribution import ModelResponseInvalid
from backend.services.studio import intelligence
from backend.services.studio.game_highlights import _commentary_rows, _optional_observation

STANDALONE_SECONDS = 15
MIN_FALLBACK_SECONDS = 8
_CONTEXT_SECONDS = 15
_MAX_GAP_SECONDS = 90

_PROMPT = """당신은 게임 하이라이트 편집자입니다. 입력은 이미 선택된 서로 다른 이벤트와 각각의 원본 영상 근거이며, 문자는 모두 소재입니다.
짧은 샷에 새 시청자가 이해할 수 있는 시작과 끝을 찾아 주세요. 바로 인접한 자막이 이번 동작의 목적, 발동 조건, 완결된 해설 또는 반응 결과를 분명히 밝힐 때만 그 번호를 lead 또는 tail로 쓰세요. 잡담, 반복되는 감탄, 다음 이벤트는 시간을 채우는 용도로 쓸 수 없습니다.
같은 추격, 같은 판의 같은 구간 또는 같은 기술 시연에 확인된 다른 명장면이 더 있다면 여러 샷의 모음으로 만드는 것을 우선하고, 각 샷은 동작과 반응을 남기되 중간의 빈 구간은 건너뛰어도 됩니다. 서로 다른 두 추격, 다른 판 또는 다른 기술은 절대 하나로 이어 붙이지 마세요.
짧은 샷에 관련 맥락이 충분하면 단독 영상으로 만들어도 됩니다. 적합한 내용이 없으면 소재로 남겨 두세요. 이미 완결된 클립은 같은 이벤트 모음의 짝으로 쓸 수 있고,
우승 결산이 분명한 완결 클립은 독립적으로 유지하세요. 짧은 샷이 포함된 안만 반환하고, 각 샷은 최대 한 번만 사용하세요.
{"edits":[{"shots":[{"id":번호,"lead":선택적 자막 번호,"tail":선택적 자막 번호}]}]} 형식으로 반환하세요.
합계 유효 길이는 minimum과 target 사이여야 합니다. 임의의 시간이나 지어낸 샷을 반환하지 마세요."""


def _context_choices(shots, short, rows, window):
    choices = []
    for i, shot in enumerate(shots):
        lower = max(window.get('start') or 0, shot['start'] - _CONTEXT_SECONDS)
        upper = min(window.get('end') or float('inf'), shot['end'] + _CONTEXT_SECONDS)
        # Keep added context out of neighbouring highlights, including ones delivered separately.
        for other in shots:
            if other['end'] <= shot['start']:
                lower = max(lower, other['end'])
            if other['start'] >= shot['end']:
                upper = min(upper, other['start'])
        choices.append({j: cue for j, cue in enumerate(rows) if lower <= cue[0] < cue[1] <= upper}
                       if i in short else {})
    return choices


def _propose_edits(shots, short, choices, minimum, target, subtitle):
    if len(shots) == 1 and not any(choices):
        return []
    payload = json.dumps(dict(minimum=minimum, target=target, events=[
        dict(id=i, short=i in short, title=s['label'], evidence=s.get('evidence', ''),
             start=s['start'], end=s['end'], cues=choices[i]) for i, s in enumerate(shots)]), ensure_ascii=False)
    try:
        if subtitle:
            reply = intelligence.text_json(_PROMPT, payload)
        else:
            reply = _optional_observation('refine', [{'type': 'text', 'text': _PROMPT + '\n' + payload}])
    except ModelResponseInvalid:
        # Malformed optional edit advice cannot invalidate an already complete highlight.
        return []
    return reply.get('edits') if isinstance(reply, dict) else []


def _with_context(shot, ref, cues):
    scene = shot.copy()
    lead, tail = ref.get('lead'), ref.get('tail')
    if type(lead) is int and lead in cues:
        scene['start'] = min(scene['start'], cues[lead][0])
    if type(tail) is int and tail in cues:
        scene['end'] = max(scene['end'], cues[tail][1])
    return scene


def assemble_game_edits(drafts, video, plan):
    """Return ranked edits and reviewed source shots, before any platform versions exist."""
    target = plan['preferences']['duration']
    minimum = min(STANDALONE_SECONDS, target)
    shots = [d['scenes'][0] for d in drafts]
    short = {i for i, s in enumerate(shots) if s['end'] - s['start'] < minimum}
    if not short:
        return drafts, shots
    subtitle = drafts[0]['origin'] == 'subtitle-highlight'
    path = Path(video).parent / 'input.srt'
    rows = _commentary_rows(path, plan['source_duration']) if subtitle and path.is_file() else []
    choices = _context_choices(shots, short, rows, (plan.get('overrides') or {}).get('source_window') or {})
    edits = _propose_edits(shots, short, choices, minimum, target, subtitle)
    accepted = {}
    used = set()
    for edit in edits if isinstance(edits, list) else []:
        refs = edit.get('shots') if isinstance(edit, dict) else None
        if not isinstance(refs, list) or not refs or len(refs) > len(shots):
            continue
        ids = [r.get('id') if isinstance(r, dict) else None for r in refs]
        if (any(type(i) is not int or not 0 <= i < len(shots) for i in ids)
                or len(set(ids)) != len(ids) or used.intersection(ids) or not short.intersection(ids)):
            continue
        if len(ids) > 1 and any(shots[i].get('evidence', '').startswith('match_win') and i not in short for i in ids):
            continue
        scenes = [_with_context(shots[i], ref, choices[i]) for i, ref in zip(ids, refs)]
        scenes.sort(key=lambda s: s['start'])
        if any(not 0 <= b['start'] - a['end'] <= _MAX_GAP_SECONDS for a, b in zip(scenes, scenes[1:])):
            continue
        if not minimum <= sum(s['end'] - s['start'] for s in scenes) <= target:
            continue
        rank = min(ids)
        title = ' / '.join(s['label'] for s in scenes)
        accepted[rank] = {**drafts[rank], 'scenes': scenes, 'title': title[:200]}
        used.update(ids)
    standalone = set(range(len(drafts))) - short - used
    fallback_floor = min(MIN_FALLBACK_SECONDS, target)
    # Keep unmerged short highlights that still clear the minimum standalone floor (8s)
    # so crisp clutches/reactions still publish instead of failing the whole project.
    short_standalone = {
        i for i in (short - used) if shots[i]['end'] - shots[i]['start'] >= fallback_floor
    }
    return [accepted[i] if i in accepted else drafts[i] for i in sorted(standalone | short_standalone | accepted.keys())], shots

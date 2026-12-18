"""Outcome review, elimination counter checks, and highlight title shaping for game highlights."""
from __future__ import annotations

import json
import re
from pathlib import Path

from backend.core.failure_attribution import ModelResponseInvalid


def _gh():
    from backend.services.studio import game_highlights as m
    return m


def _highlight_title(row, fallback, *, paired=False, language="source"):
    gh = _gh()

    def clause(key):
        value = row.get(key)
        if not isinstance(value, str) or gh._INTERPRETATION.search(value):
            return ""
        if row.get("outcome") != "match_win" and gh._FINAL_WIN_CLAIM.search(value):
            return ""
        return " ".join(value.split()).strip("。，,. ·")

    def fits(text):
        if re.search(r"[\u3040-\u9fff\uac00-\ud7af]", text):
            return len(text) <= 20
        return len(text) <= 58 and len(text.split()) <= 9

    subject, detail, core = (clause(key) for key in ("subject", "detail", "core"))
    if paired and row.get("outcome") == "action_feedback":
        action, result, reaction = (clause(key) for key in ("action", "result", "reaction"))
        if action and result:
            chinese = language == "zh" or (
                language == "source" and re.search(r"[\u4e00-\u9fff]", action + result)
                and not re.search(r"[\u3040-\u30ff]", action + result)
            )
            joiner = "后" if chinese else ("、" if language == "ja" else ", ")
            game_title = action + joiner + result
            # Describe one game event first, then only the immediate gesture.
            subject = game_title if fits(game_title) else result
            detail = reaction
    if subject and detail and detail not in subject:
        separator = "，" if re.search(r"[\u3040-\u9fff]", subject) else " · "
        combined = subject + separator + detail
        if fits(combined):
            return combined
    return next((part for part in (subject, core) if part and fits(part)), fallback)


def _review_times(scene, reaction):
    span = scene.end - scene.start
    times = [scene.start + span * (i + 0.5) / 8 for i in range(8)]
    if reaction is not None and scene.start < reaction < scene.end:
        # Keep full-window context and include the onset before the loudest moment of a gesture.
        step = min(1, span / 24, (reaction - scene.start) / 5, (scene.end - reaction) / 3)
        nearest = sorted(range(1, 7), key=lambda i: abs(times[i] - reaction))[:4]
        for index, at in zip(nearest, (reaction - 4 * step, reaction - step, reaction, reaction + 2 * step)):
            times[index] = at
    return sorted(times)


def _elimination_change(readings, same_match):
    """Confirm a multi-elimination from the player's own cumulative counter."""
    if same_match is not True or not isinstance(readings, list) or len(readings) != 8:
        return None
    values = [v for v in readings if v is not None]
    if (len(values) < 3 or any(type(v) is not int or v < 0 for v in values)
            or any(a > b for a, b in zip(values, values[1:]))):
        return None
    first, last = values[0], values[-1]
    if last - first >= 2 and (len(set(values)) >= 3 or
                              (values.count(first) >= 2 and values.count(last) >= 2)):
        return first, last
    return None


def _counter_box(box):
    return (isinstance(box, list) and len(box) == 4 and
            all(type(v) is int and 0 <= v <= 1000 for v in box) and
            box[0] < box[2] and box[1] < box[3])


def _review_eliminations(video, scene, row, reference_box=None):
    gh = _gh()
    counts = row.get("elimination_counts")
    continuous = row.get("same_match")
    change = gh._elimination_change(counts, continuous)
    box = row.get("elimination_box")
    if change or continuous is not True or row.get("impact") != "routine":
        return change, None
    readable = [v for v in counts if type(v) is int and v >= 0] if isinstance(counts, list) else []
    partial = len(readable) >= 2 and readable[-1] - readable[0] == 1
    missing = not readable and re.search(r"\b(?:kills?|knockouts?|eliminat\w*|badges?|K\.?O\.?)\b|淘汰|击杀|撃破|徽章|バッジ", scene.evidence or "", re.I)
    if not (partial or missing):
        return None, None
    times = gh._review_times(scene, None)
    with gh.tempfile.TemporaryDirectory(prefix="ac-game-eliminations-") as folder:
        frames = gh.intelligence.sample(video, times, Path(folder))
        if not gh._counter_box(box) and gh._counter_box(reference_box):
            # A neighbouring candidate can locate the HUD. Only transcribe the
            # current clip; a different field or an unreadable label is unknown.
            box = reference_box
        if not gh._counter_box(box):
            # The full-window review can miss a small tally. Locate it on this
            # clip before asking the independent reader to transcribe its digits.
            prompt = ("이 플레이어 본인의 누적 처치/킬 수(K.O. / Kills 등)를 찾으세요. 순위(PLACE), 남은 인원, 다른 플레이어는 박스로 잡지 마세요. "
                      "JSON 객체 하나를 반환하세요. box는 필드명과 수치를 포함한 전체 이미지 좌표 [좌,상,우,하]이며, "
                      "0~1000입니다. 위치를 못 찾으면 null로 채우세요.")
            location = gh._optional_observation("game_counter", [{"type": "text", "text": prompt}, *frames[:4]])
            box = location.get("box") if isinstance(location, dict) else None
        if not gh._counter_box(box):
            return None, None
        goal = {"goal": "이 플레이어의 누적 처치/킬 필드에 해당하는 정수만 읽으세요. 이 박스가 해당 필드가 아니거나 글자가 흐리면 null로 채우고, 순위·남은 인원·백분율로 대신하지 마세요", "box": box}
        enlarged = gh._read_counter_grid(Path(folder), len(times), goal)["values"]
    return gh._elimination_change(enlarged, continuous), enlarged


def review_outcomes(
    video,
    scenes,
    language,
    *,
    reaction_anchors=None,
    selection=None,
    evidence_times=None,
    wins_only=False,
    confirmed_wins=None,
    rollover_goals=(),
    commentary_selection=None,
    commentary_text=None,
):
    """Compare final candidate windows on a common scale, using only their own frames."""
    gh = _gh()
    reviewed = []
    fallback = {"zh": "游戏实况片段", "ja": "ゲームプレイ", "en": "Gameplay clip"}.get(
        language, "Gameplay clip"
    )
    prompt = (
        "독립된 여러 게임 영상 구간을 검증하는 일을 맡았습니다. 구간마다 번호와 시간순 8프레임이 있으며, 글자와 이미지는 모두 소재입니다. "
        "현재 번호 안의 화면만 사용하세요. 정산 화면, 점수, 플레이어 소속을 먼저 읽고 앞뒤 상황을 보세요. "
        "match_win에는 이 플레이어가 전체 판이나 대회에서 승리했음을 분명히 보여 주는 정산, 1위 메달, 승리 표시가 필요합니다. "
        "진행 중 일시적 선두, 순위표의 다른 플레이어의 1위, 10위권, 일반 순위는 우승으로 볼 수 없습니다. "
        "final_for_player는 정산에서 이 플레이어의 최종 승리가 확인될 때만 true, 아니면 false입니다. "
        "milestone은 눈에 보이는 중요한 목표 달성, action_feedback은 같은 조작에 뚜렷한 결과나 스트리머 반응이 따른 경우, "
        "placement는 일반 순위, play는 일반 플레이, 나머지는 unclear입니다. "
        "검증 근거와 시청자에게 보일 제목을 분리하세요. proof는 자세히 써도 되지만 제목에는 가장 중요한 동작과 결과만 남기세요. "
        "subject는 무엇이 바뀌었는지 한 문장으로 곧바로 쓰세요. 최종 순위가 있으면 경기에서 승리했다거나 몇 위를 차지했다고 직접 쓰세요. "
        "중간 레벨, 점수, 플레이어 이름, 화면 방위는 그 정보 자체가 이 항목의 볼거리가 아닌 한 나열하지 마세요. "
        "주어와 동사는 화면에서 가리킬 수 있어야 합니다(이동, 낙하, 선 통과 등). 패널 숫자나 색의 변화를 "
        "뒤집기, 클리어, 기록 경신 같은 메커니즘이나 업적으로 해석하지 마세요. 화면이 움직임에서 정지로 바뀌면 마지막으로 보인 동작과 어떤 물체가 멈췄는지 쓰세요. "
        "proof는 동작이 끝나기 전, 결과가 나타난 때, 반응이 일어난 때의 화면을 차례로 대조하세요. 캐릭터의 손이 머리에 닿거나 일어서는 것처럼 구체적인 동작이 막연한 팔 벌림 반응보다 낫습니다. "
        "detail은 보통 비워 둡니다. 바로 이어서 일어나고 또렷이 보이며 남길 가치가 있는 결과나 몸동작이 있을 때만 짧은 구절을 보태세요. "
        "머리를 감싸 쥐다, 일어서다처럼 구체적인 동작을 쓰고, 눈에 띄는 반응 같은 상투구나 기분·동기 추측은 쓰지 마세요. "
        "화면이 계속 정지해 있으면 마지막 조작을 지어내지 마세요. 인물이 화면 밖으로 나갔다고 일어섰다고 추측하지 마세요. "
        "두 부분을 합쳐 한국어는 12~24자가 적당하고 최대 30자, 영어는 최대 9단어입니다. 반복하지 마세요. "
        "마일스톤에는 얻은 구체적인 칭호나 표시된 결과만 쓰고, 제목에서 전체 판 승리를 내세우려면 match_win과 일치해야 합니다. "
        "core에는 가장 중요한 사실만 남긴 예비용 초단문 제목을 쓰며, 한국어는 최대 12자, 영어는 최대 5단어입니다. "
        f"제목 언어={language}이며, source이면 소재의 언어를 따르세요. "
        "frame에는 구간 내 1–8의 정수로 가장 분명한 증거 프레임을 표시하고, proof에는 읽을 수 있는 표식이나 관찰한 구체적 변화를 적으세요. "
    )
    if commentary_selection is None:
        prompt += '반환 형식(JSON만): {"reviews":[{"id":"번호","outcome":"분류","final_for_player":false,"frame":5,"proof":"근거","subject":"주 문장","detail":"선택 구절","core":"초단문 주 문장"}]}.'
    if wins_only:
        prompt += (" 이번 묶음은 이 플레이어의 전체 판 승리 최종 정산만 조사합니다. 승률, 생존 인원을 언급했거나 다른 선수의 1위가 보인다는 이유만으로 승리로 보고하지 마세요. "
                   "정산 페이지, 우승 표식, 소속을 반드시 대조하고 현재 번호의 화면으로 입증되는 사실만 쓰세요.")
    if selection is not None:
        prompt += (" 항목마다 standalone도 반환하세요: independent는 구간 안에서 다시 볼 만한 조작이나 결과를 독립적으로 검증할 수 있음, "
                   "routine은 일반 진행과 반복 플레이, aftermath는 사후 반응만 보임, unclear는 증거 부족입니다. "
                   "지명 단서를 프레임마다 대조해 검증하고, 화면 속 목표와 그 목표를 달성한 실제 변화를 적으세요. "
                   "같은 수치가 이 구간에서 처음 나타났다는 것만으로 이번 판의 첫 달성을 입증하지 못합니다. rollover는 목표 수치 이후 초깃값으로 돌아갔는지 확인하세요. "
                   "마일스톤 제목에는 프레임에서 실제로 일어난 변화, 특히 카운터나 레벨이 어떤 값에서 어떤 값으로 바뀌었는지 쓰세요. "
                   "게임 배경지식으로 클리어, 엔딩, 오류, 새 단계의 별칭을 추정하지 마세요. 게임이 표시하지 않은 용어는 더하지 마세요. "
                   "이전 판의 정지 정산에서 새 판으로 이어지는 장면, 상한에 도달한 뒤 계속 변하지 않는 숫자는 새 마일스톤이 아닙니다. "
                   "조작이 알아볼 수 있다는 것만으로는 독립 클립이 되지 않으며, 같은 판 안의 평범한 수치 증가나 색 전환은 routine으로 채우세요.")
    if commentary_selection is not None:
        prompt += (
            " 해설 포함 게임 플레이의 후보입니다. 지명과 원문 발언은 조작을 찾는 데만 쓰고, 먼저 이 플레이어의 화면을 본 뒤 독립 클립 여부를 정하세요. "
            "항목마다 impact를 반환하세요: podium=판에서 최종 상위 3위 정산에 진입(final_rank에 이 플레이어의 최종 정수 순위), "
            "recovery=임박한 실패 위험이 실제로 있었고 눈에 보이는 조작으로 벗어남, streak=여러 단계가 이어져 평범한 한 방을 분명히 넘는 연쇄를 이룸, "
            "elimination=명확한 연속 처치 또는 핵심 상대의 탈락, milestone=검증 가능한 중대한 목표나 보상, 그 밖에는 보통 routine입니다. "
            "이 플레이어의 전적, 처치/킬 수, 콤보 또는 상태의 전후 변화를 읽으세요. 단발의 평범한 상호작용, 빛나는 이펙트, 일반적인 점수 상승, 판 중 10위권 진입, "
            "웃거나 멋지다고 말하는 것만으로는 남길 이유가 되지 않습니다. 평범한 조작+이펙트도 routine으로 채우세요. "
            "상대의 숫자를 우리 쪽 것으로 오인하지 말고, 아깝게 못 이룬 것·가정·이전 판 성적을 결과로 쓰지 마세요. "
            "before_frame과 after_frame에는 구간 안의 서로 다른 선후 프레임(1~8)을 채우고, proof에는 두 프레임의 상태와 실제 영향을 설명하세요. "
            "구간 안에서 입증할 수 없으면 routine으로 채우세요. subject에는 검증된 멋진 성과를 쓰고, 평범한 일상 동작 제목으로 연속 처치, 극적인 위기 탈출, 긴 콤보를 가리지 마세요. "
        )
        prompt += (
            " 승패 정산이 없어도 독립 클립이 될 수 있는 종류가 두 가지 더 있습니다. unexpected_reaction: 같은 연속 장면에서 분명한 "
            "뜻밖의 조작, 실수 또는 반전이 나오고, 근처 자막이 이 일에 대한 스트리머의 즉각적인 반응을 글자 그대로 짚어 줍니다. 얼굴 노출은 필요 없습니다. "
            "demonstration: 자막이 반복 가능한 요령을 설명하고, 현재 화면에서 실제로 그 조작을 수행하며 대응하는 효과가 보입니다. "
            "말로 하는 조언뿐, 메뉴 나열, 무관한 배경 화면, 일반 조작에 막연한 감탄이 붙은 것은 모두 routine입니다. "
            "before_frame과 after_frame에 각각 조작 전과 결과의 근거를 쓰세요. spoken_quote는 이 구간 자막에서 화면과 "
            "대응하는 짧은 연속 원문만 베끼고 번역하거나 말줄임표를 넣지 마세요. 화면이 입증하는 사실만 남기고, 지명이 부풀린 결과는 바로잡으며, "
            "승리하지 못했다는 이유로 다른 증거가 있는 뜻밖의 장면이나 시연을 배제하지 마세요."
        )
    if rollover_goals:
        prompt += (" 롤오버(rollover) 목표 대조: " + json.dumps(rollover_goals, ensure_ascii=False) +
                   ". 마일스톤의 근거가 해당 카운터가 지정 숫자에 도달했거나 되감긴 것이면 objective에 해당 목표 원문을 그대로 쓰고, "
                   "볼거리가 이 목표들과 무관하면 objective를 null로 채우세요. 구간 안에서 목표 숫자가 다시 나타난 것만으로는 달성으로 보지 않습니다. "
                   "목표 수치 이후 초깃값으로 돌아간 것이 보여야 하며, 다른 코드가 목표 숫자로 바뀐 것은 그 전환을 대신하지 못합니다.")
    if commentary_selection is not None:
        schema = dict(id="번호", outcome="match_win / milestone / action_feedback / placement / play / unclear", final_for_player=False, frame=5, proof="근거",
                      subject="주 문장", detail="선택 구절", core="초단문 주 문장", impact="podium / recovery / streak / elimination / milestone / unexpected_reaction / demonstration / routine", spoken_quote="",
                      final_rank=None, before_frame=1, after_frame=8, same_match=False, elimination_counts=[None] * 8, elimination_box=None, combo_before=None, combo_peak=None)
        prompt += (" 동작의 귀속은 이 플레이어의 전적 또는 카운트 표시줄의 처음과 끝 수치(처치/킬, 콤보, 점수, 목표 진행도 등)를 대조해 확인하세요. "
                   "지명이 세부를 잘못 짚었어도 처치/킬 수가 연속으로 늘어난 것처럼 화면이 입증하는 다른 성과는 남길 수 있습니다. "
                   "same_match는 같은 판에서 연속으로 진행된 경우에만 true이며, elimination_counts는 1~8번 프레임을 칸별로 우리 쪽 누적 처치/킬 수를 옮겨 적습니다. 읽을 수 없거나 해당 필드가 없거나 정산이 표시되면 null로 채우세요. elimination_box는 이 플레이어의 누적 처치/킬 수와 필드명만 감싸고, 전체 프레임 좌표 [좌,상,우,하]는 0~1000이며, 위치를 못 찾으면 null로 채우세요. 순위, 남은 인원, 상대 데이터로 수를 채우지 마세요. combo_before, combo_peak는 각각 이 플레이어의 같은 콤보의 시작 수치와 최고 수치를 읽으며, 일반 수치로 대신할 수 없고 알아볼 수 없으면 null로 채우세요. 각 필드는 객체에 따로 쓰고, proof에는 관찰만 쓰세요.")
        prompt += " 다음 형식의 JSON만 반환하세요: " + json.dumps({"reviews": [schema]}, ensure_ascii=False)
    tally_box = None
    extra_ocr_checks = 0
    for offset in range(0, len(scenes), 3):
        group = scenes[offset : offset + 3]
        parts = [{"type": "text", "text": prompt}]
        with gh.tempfile.TemporaryDirectory(prefix="ac-game-review-") as folder:
            for scene in group:
                anchor = (reaction_anchors or {}).get(scene.id)
                times = gh._review_times(scene, anchor)
                bracket = (evidence_times or {}).get(scene.id)
                if bracket and scene.start <= bracket[0] < bracket[1] < scene.end:
                    # Keep the scout's actual before/after views in the review:
                    # evenly spaced samples can miss a short-lived state.
                    free = set(range(len(times)))
                    for at in bracket:
                        index = min(free, key=lambda i: abs(times[i] - at))
                        times[index] = at
                        free.remove(index)
                    times.sort()
                cue = ""
                if (selection is not None or commentary_selection is not None) and scene.evidence:
                    cue = " 검증할 지명 단서(지명 프레임 번호는 무시하고 이 묶음의 8프레임을 기준으로 하세요): " + scene.evidence[:500]
                if commentary_text and scene.id in commentary_text:
                    cue += " 이 구간과 같은 시간대의 자막(해설 대조용이며 화면 증거가 아닙니다): " + commentary_text[scene.id]
                if anchor is not None:
                    cue = (
                        " 이 구간은 소리 변화 근처에 있으니, 먼저 게임 조작과 반응이 모두 보이는지 확인하세요. 독립 구절 action, result, reaction도 추가로 반환하세요. "
                        "먼저 게임 영역만 보세요: action에는 마지막 실제 조작을 쓰고, 끝쪽 프레임들을 비교해 result에는 게임 상황이 이후 "
                        "어떤 상태를 유지하거나 어떤 결과가 나타났는지 쓰세요. 인물 동작이나 중간 수치를 이 두 칸에 넣지 마세요. 그다음 인물을 보세요: "
                        "reaction에는 첫 반응만 주어와 함께 쓰고, 이후 의자·소품 등과의 상호작용은 지우세요. "
                        "칸마다 한국어는 약 2~8자, 영어는 1~3단어이며, action에는 접속어를 쓰지 말고 확인할 수 없는 칸은 비워 두세요. "
                    )
                parts.append(
                    {
                        "type": "text",
                        "text": f"후보 번호 {scene.id}, 아래 8프레임에는 차례로 1~8번이 붙어 있습니다. {cue}",
                    }
                )
                parts.extend(gh.intelligence.sample(video, times, Path(folder), width=768 if commentary_selection is not None else 640))
            response = gh.intelligence.vision_call_at("game_outcomes", parts)
        from backend.core.job_budget import touch_clip_job_progress
        touch_clip_job_progress()
        rows = response.get("reviews") if isinstance(response, dict) else None
        if not isinstance(rows, list):
            raise ModelResponseInvalid("게임 결산 재검토 형식이 올바르지 않습니다. 다시 시도해 주세요")
        valid_rows = [row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)]
        group_ids = {s.id for s in group}
        by_id = {row["id"]: row for row in valid_rows if row["id"] in group_ids}
        if not by_id:
            raise ModelResponseInvalid("게임 결산 재검토 결과가 후보와 일치하지 않습니다. 다시 시도해 주세요")
        if len(by_id) < len(group):
            gh.logger.warning(
                "Outcome review omitted %d/%d candidates; marking omitted rows unclear",
                len(group) - len(by_id),
                len(group),
            )
        if commentary_selection is not None:
            tally_box = next((r["elimination_box"] for r in valid_rows if gh._counter_box(r.get("elimination_box"))
                              and isinstance(r.get("elimination_counts"), list)
                              and any(type(v) is int for v in r["elimination_counts"])), tally_box)
        for scene in group:
            row = by_id.get(scene.id) or {
                "id": scene.id,
                "outcome": "unclear",
                "standalone": "unclear",
                "impact": "routine",
                "proof": "",
            }
            proof = row.get("proof")
            frame = gh._as_int(row.get("frame"))
            supported = (
                isinstance(proof, str)
                and proof.strip()
                and frame is not None
                and 1 <= frame <= 8
            )
            outcome = row.get("outcome")
            if commentary_selection is not None and outcome == row.get("impact"):
                # Compatible reviewers sometimes copy the consequence into both
                # fields. All frame, attribution and result checks still apply.
                if outcome in ("recovery", "streak", "elimination", "unexpected_reaction", "demonstration"):
                    outcome = "action_feedback"
                elif outcome == "podium":
                    outcome = "placement"
            if outcome == "match_win" and row.get("final_for_player") is not True:
                # A standings table can show somebody else's winning position.
                outcome = "unclear"
                supported = False
            tier = (
                gh._OUTCOME_TIER.get(outcome, 0)
                if supported and isinstance(outcome, str)
                else 0
            )
            if supported and outcome == "match_win":
                if confirmed_wins is not None:
                    confirmed_wins.add(scene.id)
            elif wins_only:
                continue
            tally = None
            long_chain = False
            impact = None
            peak = None
            if commentary_selection is not None:
                impact = row.get("impact")
                before, after = gh._as_int(row.get("before_frame")), gh._as_int(row.get("after_frame"))
                ordered = before is not None and after is not None and 1 <= before < after <= 8
                rank = gh._as_int(row.get("final_rank"))
                combo_start, peak = gh._as_int(row.get("combo_before")), gh._as_int(row.get("combo_peak"))
                long_chain = (row.get("same_match") is True and ordered and combo_start is not None
                              and peak is not None and 0 <= combo_start <= peak - 4 and peak >= 8)
                enlarged = None
                if supported and outcome in ("play", "action_feedback", "placement", "milestone"):
                    direct_tally = gh._elimination_change(row.get("elimination_counts"), row.get("same_match"))
                    if direct_tally:
                        tally = direct_tally
                    elif extra_ocr_checks < 2:
                        tally, enlarged = gh._review_eliminations(video, scene, row, tally_box)
                        if enlarged is not None:
                            extra_ocr_checks += 1
                if outcome == "match_win" and supported:
                    tier = 4
                elif supported and ordered and impact == "podium" and outcome in ("placement", "podium") and rank is not None and rank in (1, 2, 3):
                    tier = 3
                elif supported and long_chain and outcome in ("play", "action_feedback", "streak"):
                    tier = 2
                    impact = "streak"
                elif tally:
                    tier = 2
                    if not ordered or impact not in ("recovery", "streak", "milestone"):
                        impact = "elimination"
                elif supported and ordered and impact in ("unexpected_reaction", "demonstration"):
                    quote = row.get("spoken_quote")
                    local_text = (commentary_text or {}).get(scene.id, "")
                    tier = 2 if (outcome in ("play", "action_feedback", "milestone") and
                                 isinstance(quote, str) and len(quote.strip()) >= 3 and
                                 quote.strip().casefold() in local_text.casefold()) else 0
                elif supported and ordered and impact in ("recovery", "streak", "elimination", "milestone") and outcome in ("play", "action_feedback", "milestone"):
                    tier = 2
                else:
                    tier = 0
                commentary_selection[scene.id] = dict(
                    id=scene.id, start=scene.start, end=scene.end, nomination=scene.evidence,
                    outcome=outcome, impact=impact, before_frame=before, after_frame=after, proof=proof,
                    elimination_counts=row.get("elimination_counts"), enlarged_counts=enlarged, confirmed_eliminations=tally,
                    combo_before=combo_start, combo_peak=peak,
                    disposition="selected" if tier else ("routine" if impact == "routine" else "unclear"))
                if not tier:
                    continue
            if selection is not None:
                verdict = row.get("standalone")
                if verdict not in ("independent", "routine", "aftermath", "unclear"):
                    verdict = "unclear"
                # Preserve explicit aftermath rejections even when frame evidence is incomplete.
                disposition = "aftermath" if verdict == "aftermath" else (verdict if supported else "unclear")
                selection[scene.id] = dict(id=scene.id, start=scene.start, end=scene.end,
                                           outcome=outcome, proof=proof, nomination=scene.evidence,
                                           disposition="selected" if disposition == "independent" else disposition)
                if rollover_goals and isinstance(row.get("objective"), str) and row["objective"] in rollover_goals:
                    selection[scene.id]["objective"] = row["objective"]
                if disposition != "independent" or tier == 0:
                    selection[scene.id]["disposition"] = "unclear" if disposition == "independent" else disposition
                    continue
            title = gh._highlight_title(
                row, fallback, paired=scene.id in (reaction_anchors or {}), language=language
            ) if supported else fallback
            evidence = f"{outcome} · {frame}/8 · {proof}"[:900] if supported else ""
            effective_lang = language
            if effective_lang == "source":
                sample_text = f"{title} {proof or ''} {scene.evidence or ''}"
                if re.search(r"[\u3040-\u30ff]", sample_text):
                    effective_lang = "ja"
                elif re.search(r"[\u4e00-\u9fff]", sample_text):
                    effective_lang = "zh"
            if commentary_selection is not None and long_chain and impact == "streak" and title == fallback:
                title = {"zh": f"连击数升至{peak}", "ja": f"{peak}連鎖"}.get(effective_lang, f"{peak} Combo")
            if tally:
                change = f"{tally[0]} → {tally[1]}"
                if impact == "elimination" and title == fallback:
                    title = {"zh": f"连续淘汰（{change}）", "ja": f"撃破数 {change}"}.get(effective_lang, f"Eliminations {change}")
                evidence = f"{evidence} · K.O. {change}"
            reviewed.append(
                (tier, scene.model_copy(update={"label": title, "evidence": evidence}))
            )
    return [scene for _, scene in sorted(reviewed, key=lambda row: -row[0])]

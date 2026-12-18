"""HUD objective/counter OCR, chapter replay analysis, and commentary subtitle drafts for game highlights."""
from __future__ import annotations

import base64
import io
import json
import math
import re
import uuid
from pathlib import Path

from backend.core.failure_attribution import ModelResponseInvalid
from backend.core.failure_codes import UserFacingError
from backend.services.studio.models import Draft, Scene


def _gh():
    from backend.services.studio import game_highlights as m
    return m


def _read_game_objectives(video, duration):
    gh = _gh()
    prompt = (
        "게임 화면 안에 명시된 이번 판의 플레이 수치 목표 목록과, 그것을 재는 실시간 게임 수치를 찾으세요. "
        "방송 위젯(구독 목표 Sub Goal, 팬 목표, 후원 바, 시청자 수, 방송 타이머, 채팅창 등)은 철저히 무시하세요. "
        "게임 도전 목표 목록의 각 줄을 글자 그대로 먼저 옮겨 적고, 줄마다 실시간 게임 수치를 맞추세요. 여러 목표 중 전환/rollover(되감기) 목표는 따로 분리하고, 누적 수치는 그다음입니다. "
        "같은 칸의 서로 다른 목표도 각각 기록하고, 바로 검증할 수 있는 단계 전환을 우선하세요. 화면에 명시된 게임 목표 목록이 없으면 빈 배열을 반환하세요. "
        "goal은 목표 문구를 그대로 옮기고 target은 정수입니다. mode는 reach 또는 rollover(지정 수치에 도달한 뒤 처음으로 되감김)입니다. "
        "box는 목표 목록이 아니라 실시간 수치와 그 필드명을 감싸며, 좌표는 전체 이미지 기준 [좌,상,우,하], 0~1000입니다. "
        '옮겨 적은 내용은 JSON 필드에만 채우고 객체 밖에는 설명을 쓰지 마세요. 반환 형식 {"visible_goal_lines":["줄별 원문"],"goals":[{"goal":"원문","target":정수,"mode":"reach 또는 rollover","box":[정수,정수,정수,정수]}]}.'
    )
    with gh.tempfile.TemporaryDirectory(prefix="ac-game-objectives-") as tmp:
        frames = gh.intelligence.sample(video, [duration * f for f in (.05, .18, .45)], Path(tmp), width=960)
        # Small stream overlays may be unreadable at the model's whole-frame
        # resolution. Supply four enlarged excerpts as well as the full image.
        from PIL import Image
        with Image.open(Path(tmp) / "0.jpg") as overview:
            width, height = overview.size
            for y in (0, height // 2):
                for x in (0, width // 2):
                    tile = overview.crop((x, y, x + width // 2, y + height // 2))
                    buf = io.BytesIO()
                    tile.resize((width, height)).save(buf, format="JPEG")
                    frames.extend([{"type": "text", "text": f"부분 확대, 글자 읽기용: 좌 {x*1000//width}, 상 {y*1000//height}. 박스 좌표는 여전히 전체 이미지 기준입니다."},
                                   {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," +
                                    base64.b64encode(buf.getvalue()).decode("ascii")}}])
        reply = gh._optional_observation("game_objectives", [{"type": "text", "text": prompt}, *frames])
    goals = []
    rows = reply.get("goals") if isinstance(reply, dict) else None
    if not isinstance(rows, list):
        return []
    for row in rows:
        if not isinstance(row, dict):
            continue
        box = row.get("box")
        if (gh._counter_box(box) and
                row.get("mode") in ("reach", "rollover") and type(row.get("target")) is int
                and row["target"] > 0 and isinstance(row.get("goal"), str) and row["goal"].strip()):
            goals.append({k: row[k] for k in ("goal", "target", "mode", "box")})
    goals.sort(key=lambda goal: goal["mode"] != "rollover")
    unique = {}
    for goal in goals:
        unique.setdefault((goal["mode"], goal["target"], tuple(goal["box"])), goal)
    return list(unique.values())[:2]


def _optional_observation(phase, parts):
    gh = _gh()
    try:
        return gh.intelligence.vision_call_at(phase, parts)
    except gh.intelligence.VisionRequestError as error:
        if error.code != "invalid_response":
            raise
        # Invalid auxiliary OCR is not evidence. The ordinary visual nomination
        # and independent in-clip review can still complete.
        return {}


def _read_counter_grid(folder, count, goal):
    gh = _gh()
    from PIL import Image, ImageDraw, ImageOps

    # The grid preserves actual source pixels. Each numbered tile represents
    # exactly one frame, irrespective of whether the scout nominated an event.
    grid = Image.new("RGB", (6 * 146, math.ceil(count / 6) * 78), "#262626")
    draw = ImageDraw.Draw(grid)
    for i in range(count):
        x, y = (i % 6) * 146, (i // 6) * 78
        frame_path = folder / f"{i}.jpg"
        if frame_path.exists():
            with Image.open(frame_path) as frame:
                x0, y0, x1, y1 = goal["box"]
                # Tolerate small localization errors without losing adjacent labels.
                crop = frame.crop((max(0, x0 - 18) * frame.width // 1000, max(0, y0 - 24) * frame.height // 1000,
                                   math.ceil(min(1000, x1 + 18) * frame.width / 1000),
                                   math.ceil(min(1000, y1 + 24) * frame.height / 1000)))
                tile = ImageOps.contain(crop, (144, 60), Image.Resampling.NEAREST)
                grid.paste(tile, (x, y + 16))
        draw.text((x + 2, y), str(i + 1), fill="white")
    buf = io.BytesIO()
    grid.save(buf, format="PNG")
    content = [
        {"type": "text", "text": "이 목표에 해당하는 실시간 게임 카운트를 칸별로 옮겨 적으세요. 하이라이트 판단은 하지 않습니다. 목표는 "
         + json.dumps(goal["goal"], ensure_ascii=False) +
         f". 번호 1–{count}에 따라 {count}개 수치를 차례로 반환하세요. 순수 십진수는 정수로 바꾸고(00은 0), 나머지는 null로 채우세요. "
         'JSON 객체로 반환하고 각 줄을 문자열 하나로 쓰세요. 예: {"rows":["3 3 4 4 _ 5","6 6 7 7 7 8"]}. '
         '공백으로 구분하고 알아볼 수 없는 칸은 _로 표시하세요. 한 줄은 6칸이며 마지막 줄은 실제 칸 수만큼, 반복된 값도 옮겨 적으세요.'},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," +
         base64.b64encode(buf.getvalue()).decode("ascii")}},
    ]
    response = gh._optional_observation("game_counter", content)
    rows = response.get("rows") if isinstance(response, dict) else None
    values = []
    if isinstance(rows, list) and len(rows) == math.ceil(count / 6):
        for index, row in enumerate(rows):
            size = min(6, count - index * 6)
            if isinstance(row, str):
                row = [int(v) if re.fullmatch(r"[0-9]{1,15}", v) else None for v in row.split()]
            values.extend(row if isinstance(row, list) and len(row) == size else [None] * size)
    return {**goal, "values": values}


def _reconcile_counter_tracks(tracks):
    # Two objectives can point to exactly the same readout. Only use readings
    # from the same sampled frame and region; conflicting digits stay unknown.
    for i, track in enumerate(tracks):
        for other in tracks[i + 1:]:
            if track.get("box") and track["box"] == other.get("box"):
                values = []
                for left, right in zip(track["values"], other["values"]):
                    observed = {v for v in (left, right) if type(v) is int and v >= 0}
                    values.append(observed.pop() if len(observed) == 1 else None)
                track["values"] = other["values"] = values


def _visible_goal_changes(tracks, frame_count):
    """Locate a visible numeric objective independently of editorial nominations."""
    if not isinstance(tracks, list):
        return []
    changes = []
    for track in tracks[:2]:
        if not isinstance(track, dict):
            continue
        label, mode, target = (track.get(k) for k in ("goal", "mode", "target"))
        values = track.get("values")
        if not (isinstance(label, str) and label.strip() and mode in ("reach", "rollover")
                and type(target) is int and target > 0 and isinstance(values, list)
                and len(values) == frame_count):
            continue
        for index, (old, new) in enumerate(zip(values, values[1:]), 1):
            if not all(type(v) is int and v >= 0 for v in (old, new)):
                continue
            crossed = old < target <= new if mode == "reach" else (
                old == target and new < old or old == target - 1 and new == 0 and new < old
            )
            if crossed:
                changes.append({"before": index, "after": index + 1, "objective": label,
                                "evidence": f"화면 목표 {label[:100]}; 상태 값 {old} → {new}, 전환을 확인하세요."})
                break
    return changes


def _rollover_pair(readings, target):
    """Return evidence times only for two adjacent, legible target-to-zero readings."""
    for (before, old), (after, new) in zip(readings, readings[1:]):
        if type(old) is int and type(new) is int and old == target and new == 0:
            return [before, after]
    return None


def _confirm_rollover(video, scene, audit, goals, samples, nominated_goal):
    gh = _gh()
    if audit["outcome"] != "milestone":
        return True
    for goal in goals:
        label = goal["goal"]
        # The review can identify a different outcome than the nomination.
        # Bind its numeric headline even if the objective is in the proof only.
        named = any(label.casefold() in str(audit.get(field, "")).casefold()
                    for field in ("nomination", "proof"))
        reset_title = re.search(r"回[绕繞卷]|归零|歸零|roll[ -]?over|rolls? over|resets?", scene.label, re.I)
        number = re.search(rf"(?<![0-9A-Za-z]){goal['target']}(?![0-9A-Za-z])", scene.label)
        if label not in (audit.get("objective"), nominated_goal) and not (number and (named or reset_title)):
            continue
        target = goal["target"]
        readings = [(t, v) for t, v in samples.get(label, []) if scene.start <= t < scene.end]
        pair = gh._rollover_pair(readings, target)
        if not pair:
            # Coarse scouting may skip a short-lived state. Read the same HUD
            # independently at higher density before rejecting the nomination.
            times = [scene.start + (scene.end - scene.start) * (i + .5) / 16 for i in range(16)]
            with gh.tempfile.TemporaryDirectory(prefix="ac-game-rollover-") as folder:
                gh.intelligence.sample(video, times, Path(folder))
                track = gh._read_counter_grid(Path(folder), len(times), goal)
            pair = gh._rollover_pair(list(zip(times, track["values"])), target)
        audit.update(objective=label, rollover_times=pair)
        if pair is None:
            audit["disposition"] = "unconfirmed_goal"
            return False
        return True
    # A failed or incomplete goal locator may leave a named reset without a HUD
    # region. A sighting of its target cannot independently establish success.
    nomination = audit["nomination"]
    for target in re.findall(r"(?<![0-9A-Za-z])(\d+)\s*(?:rollover\b|回[绕繞])", nomination, re.I):
        if re.search(rf"(?<![0-9A-Za-z]){target}(?![0-9A-Za-z])", scene.label):
            audit["disposition"] = "unconfirmed_goal"
            return False
    return True


def analyze_game_chapters(video, prefs, duration, instruction, on_stage, *, window_start=0.0):
    gh = _gh()
    # A single whole-replay scan lets the loud ending compete with every quiet
    # objective before any candidate gets its own review frames.
    win_start = max(0.0, float(window_start or 0.0))
    win_end = win_start + duration
    count = min(6, math.ceil(duration / 420))
    peaks = [p for p in gh.reaction_times(video, win_end, prefs.duration) if win_start <= p <= win_end]
    pair = gh.verify_reaction(video, peaks[0], win_end, prefs.duration) if peaks else None
    if peaks and not pair:
        # A dense nomination may return no pair (or unusable timestamps).
        # The audio landmark still deserves one independent visual review.
        start = max(win_start, min(peaks[0] - .65 * prefs.duration, win_end - prefs.duration))
        pair = Scene(id="audio-landmark", start=start, end=min(win_end, start + prefs.duration))
    scenes = [pair] if pair else []
    audit = {}
    anchors = {pair.id: (peaks[0] - 3, peaks[0] + 3)} if pair else {}
    chapter_ranges = []
    goals = gh._read_game_objectives(video, win_end)
    goal_labels = [g["goal"] for g in goals]
    rollover_goals = [g for g in goals if g["mode"] == "rollover"]
    samples_by_scene = {}
    nominated_goals = {}
    prompt = (
        "이 영상은 긴 게임 다시보기의 한 구간입니다. 화면 속 이번 판 목표를 먼저 읽고 앞뒤 게임 상태와 대조해, 이 구간에서 가장 남길 만한 이벤트를 최대 둘까지 독립적으로 찾으세요. "
        "명시된 목표를 이 구간에서 달성, 처음 상한에 도달, 중대한 단계 전환, 승부 결정, 독특한 조작이 뚜렷한 결과를 낸 경우를 우선하세요. "
        "스트리머가 반응하지 않아도 목표 목록과 상태 표시줄이 대응하는지 확인하세요. 목표 문구가 계속 떠 있다는 것만으로는 완료의 증거가 아닙니다. "
        "점수나 진행도가 낮은 값에서 목표에 도달해야 인정하며, 이 구간 시작부터 상한을 유지한 것은 인정하지 않습니다. 일반적인 점수 상승·레벨업, 평범한 맵 이동·몹 사냥, "
        "일상적 조작, 정지 화면에서 자리를 뜨거나 얼굴을 가리는 것, 이전 판 정산에서 다음 판으로 이어지는 장면은 따로 꼽지 마세요. 독립 이벤트가 없으면 빈 배열을 반환하세요. "
        "rollover 목표를 볼거리로 지명할 때 objective에는 목표 원문을 그대로 쓰고, 목표 수치 이후 초깃값으로 돌아갔는지 확인하세요. "
        "그 수치가 다시 표시되었다는 이유만으로는 지명할 수 없습니다. 그 밖의 독립 이벤트는 objective를 null로 채우세요. "
        "before와 after는 같은 이벤트의 변화 전·후 프레임 번호(1부터)이며, 변화에 가장 가까운 두 프레임을 고르세요. "
        "events 배열을 담은 JSON 객체만 반환하세요. 배열 항목 형식은 "
        "{\"before\":4,\"after\":5,\"objective\":null,\"evidence\":\"목표 및 전후로 보이는 근거\"}."
    )
    if instruction:
            prompt += "\n사용자 제작 요구(화면이 뒷받침할 때만 따르세요): " + instruction
    for chapter in range(count):
        if on_stage:
            on_stage(f"게임 리플레이 스캔 중 {chapter + 1}/{count}")
        left = win_start + duration * chapter / count
        right = win_start + duration * (chapter + 1) / count
        # A lead-in lets the next chapter see what changed across the boundary.
        start = max(win_start, left - min(30, prefs.duration))
        stop = min(right, win_end - .1)
        times = [start + (stop - start) * i / 47 for i in range(48)]
        chapter_ranges.append([left, right])
        with gh.tempfile.TemporaryDirectory(prefix="ac-game-chapter-") as tmp:
            reminder = (" 앞서 본 목표 문구(현재 화면에서도 확인될 때만 옮겨 적으세요): " +
                        json.dumps(goal_labels, ensure_ascii=False)) if goal_labels else ""
            parts = [{"type": "text", "text": prompt + reminder}]
            frames = gh.intelligence.sample(video, times, Path(tmp))
            index = 0
            for part in frames:
                if part.get("type") == "text":
                    index += 1
                    part["text"] = f"프레임 {index}, " + part["text"]
            parts.extend(frames)
            response = gh.intelligence.vision_call_at("game_chapter", parts)
            from backend.core.job_budget import touch_clip_job_progress
            touch_clip_job_progress()
            tracks = [gh._read_counter_grid(Path(tmp), len(times), goal) for goal in goals]
        gh._reconcile_counter_tracks(tracks)
        chapter_samples = {
            track["goal"]: list(zip(times, track["values"])) for track in tracks if track["mode"] == "rollover"
        }
        rows = response.get("events") if isinstance(response, dict) else None
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list):
            gh.logger.warning("Game chapter %d returned non-list events; skipping chapter", chapter + 1)
            rows = []
        changes = gh._visible_goal_changes(tracks, len(times))
        for n, row in enumerate(rows[:2] + changes):
            if not isinstance(row, dict):
                gh.logger.warning("Game chapter %d skipped non-dict event row", chapter + 1)
                continue
            first, last, proof = gh._as_int(row.get("before")), gh._as_int(row.get("after")), row.get("evidence")
            if (first is None or last is None or
                    not 1 <= first < last <= len(times) or not isinstance(proof, str)):
                gh.logger.warning("Game chapter %d skipped malformed frame nomination", chapter + 1)
                continue
            before, after = times[first - 1], times[last - 1]
            if after <= left or not proof.strip():
                continue
            # Centre the cut on the observed change. A wide scout bracket may
            # miss the transition; the subsequent in-clip review must confirm it.
            pivot = (before + after) / 2
            clip_start = max(win_start, min(pivot - prefs.duration / 2, win_end - prefs.duration))
            clip_end = min(win_end, clip_start + prefs.duration)
            if clip_end <= clip_start:
                gh.logger.warning("Game chapter %d skipped invalid clip bounds [%.2f, %.2f]", chapter + 1, clip_start, clip_end)
                continue
            ident = f"chapter-{chapter + 1}-{n + 1}"
            try:
                scene = Scene(id=ident, start=clip_start, end=clip_end, evidence=proof[:500])
            except Exception as exc:  # noqa: BLE001 — guard pydantic ValidationError (PYTHON-FASTAPI-CJ)
                gh.logger.warning("Game chapter %d skipped invalid scene %s: %s", chapter + 1, ident, exc)
                continue
            scenes.append(scene)
            anchors[ident] = (before, after)
            samples_by_scene[ident] = chapter_samples
            nominated_goals[ident] = row.get("objective")
    if on_stage:
        on_stage("후보의 독립 이벤트와 화면에 보이는 결과를 재검토하는 중")
    reaction_anchors = {pair.id: peaks[0]} if pair else {}
    ranked = gh.review_outcomes(video, scenes, prefs.language, reaction_anchors=reaction_anchors,
                                selection=audit, rollover_goals=[g["goal"] for g in rollover_goals],
                                evidence_times={s.id: anchors[s.id] for s in scenes if s is not pair})
    kept = []
    for scene in ranked:
        row = audit[scene.id]
        if not gh._confirm_rollover(video, scene, row, rollover_goals,
                                    samples_by_scene.get(scene.id, {}), nominated_goals.get(scene.id)):
            continue
        # Overlapping clips can contain different achievements. Merge only
        # when the reviewed kind and the source evidence time agree.
        for old in kept:
            if row["outcome"] != audit[old.id]["outcome"]:
                continue
            prior = audit[old.id]
            if row.get("rollover_times") and prior.get("rollover_times"):
                if row["objective"] != prior["objective"]:
                    continue
                a, b = row["rollover_times"]
                c, d = prior["rollover_times"]
            else:
                a, b = anchors[scene.id]
                c, d = anchors[old.id]
            if min(b, d) > max(a, c):
                row["disposition"] = "duplicate"
                break
        else:
            if len(kept) < 6:
                kept.append(scene)
            else:
                row["disposition"] = "limit"
    if not kept and scenes:
        kept = gh._fallback_nominated_scenes(scenes, audit, limit=3)
        if kept:
            gh.logger.warning(
                "Game chapter outcome review left 0 clips; falling back to %d nominated scene(s)",
                len(kept),
            )
    if not kept:
        raise UserFacingError("이 리플레이에서 독립 영상으로 만들 만한 동작이나 결과를 찾지 못했습니다", code="timeline_empty")
    chapter_span = (duration / count) + min(30, prefs.duration)
    return kept, {
        "duration": duration,
        "sample_interval": round(chapter_span / 47, 2),
        "note": "게임 리플레이를 구간별로 스캔해 핵심 동작과 결과를 독립적으로 검증했습니다. 분류와 정렬은 직접 확인해야 합니다.",
        "chapters": chapter_ranges,
        "objectives": goals,
        "audio_change_times": peaks,
        "selection": list(audit.values()),
    }


def _recover_result_windows(video, rows, duration, prefs, ranked, confirmed):
    gh = _gh()
    # Retrospective commentary can follow the results by a whole subtitle cue.
    # A phrase only authorizes a look inside the already enabled visual route.
    windows = []
    last_cue = -float("inf")
    for at, _, text in rows:
        if at - last_cue < prefs.duration or not gh._RESULT_CUE.search(text):
            continue
        last_cue = at
        if any(s.id in confirmed and s.start <= at + prefs.duration and
               s.end >= at - 1.6 * prefs.duration for s in ranked):
            continue
        for offset in (-1.6, -.8, 0):
            start = max(0, min(duration - prefs.duration, at + offset * prefs.duration))
            if not any(abs(start - s.start) < .5 for s in windows):
                windows.append(Scene(id=uuid.uuid4().hex, start=start,
                                     end=min(duration, start + prefs.duration)))
        if len(windows) >= 9:
            break
    wins = gh.review_outcomes(video, windows, prefs.language, wins_only=True) if windows else []
    recovered = []
    for win in wins:
        if not any(min(win.end, s.end) > max(win.start, s.start) for s in recovered):
            recovered.append(win)
    return recovered + [s for s in ranked if not any(
        min(win.end, s.end) - max(win.start, s.start) > .45 * min(win.end - win.start, s.end - s.start)
        for win in recovered)]


def _commentary_rows(path, duration):
    """Preserve the entire ASR cue. Sub-cue times are estimates for scouting, verified on video."""
    gh = _gh()
    rows = []
    for cue in gh.pysrt.open(str(path), encoding="utf-8-sig"):
        start = cue.start.ordinal / 1000
        end = min(duration, cue.end.ordinal / 1000)
        text = " ".join(cue.text.split())
        if not text or start < 0 or start >= end:
            continue
        if end - start <= 12 and len(text) <= 240:
            rows.append((start, end, text))
            continue
        # Prefer clause boundaries. Bound an unpunctuated passage as well, including CJK.
        at = 0
        while at < len(text):
            stop = min(at + 180, len(text))
            boundary = re.search(r"[.!?。！？]+(?=\s|$)|[。！？]+", text[at:stop])
            if boundary:
                stop = at + boundary.end()
            elif stop < len(text):
                space = text.rfind(" ", at + 1, stop + 1)
                if space > at:
                    stop = space
            fragment = text[at:stop].strip()
            if fragment:
                rows.append((start + (end - start) * at / len(text), start + (end - start) * stop / len(text), fragment))
            at = stop
            while at < len(text) and text[at].isspace():
                at += 1
    return sorted(rows)


def _without_rolling_overlap(cues: list[tuple[float, float, str]]) -> str:
    """Remove only exact suffix/prefix repeats across overlapping subtitle cues."""
    words = []
    previous = []
    previous_end = 0.0
    for start, end, text in cues:
        current = text.casefold().split()
        skip = 0
        if start < previous_end:
            for size in range(min(len(previous), len(current)), 1, -1):
                if previous[-size:] == current[:size]:
                    skip = size
                    break
        words.extend(current[skip:])
        previous, previous_end = current, end
    return " ".join(words)


def _supported_commentary_quote(quote: object, cues: list[tuple[float, float, str]]) -> bool:
    if not isinstance(quote, str) or len(quote.strip()) < 3:
        return False
    text = " ".join(c[2] for c in cues).casefold()
    folded = quote.casefold()
    if folded in text:
        return True

    # Models may omit intervening cues. Require every excerpt in order within
    # the original evidence window, without reusing the same occurrence.
    parts = [part.strip() for part in re.split(r"\.{3,}|…+", folded)]
    if len(parts) < 2 or any(sum(ch.isalnum() for ch in part) < 3 for part in parts):
        return False
    return _ordered_excerpts(parts, text) or _ordered_excerpts(parts, _without_rolling_overlap(cues))


def _ordered_excerpts(parts: list[str], text: str) -> bool:
    cursor = 0
    for fragment in parts:
        index = text.find(fragment, cursor)
        if index < 0:
            return False
        cursor = index + len(fragment)
    return True


def subtitle_drafts(video, prefs, duration, instruction="", *, auto_frame_review=False, selection_log=None):
    gh = _gh()
    from backend.pipeline.failures import failure_from_speech_error
    from backend.utils.speech_recognizer import SpeechRecognitionError, generate_subtitle_for_video

    path = Path(video).parent / "input.srt"
    if not path.is_file():
        try:
            generate_subtitle_for_video(video, output_path=path)
        except SpeechRecognitionError as exc:
            raise failure_from_speech_error(str(exc)) from None
    rows = gh._commentary_rows(path, duration)
    prompt = (
        "게임 방송 해설에서 실제로 일어난 하이라이트를 지명하세요. 이번 판에서 가장 중요한 승부 결정, 역전, 목표 달성을 우선하고, "
        "그다음은 결과가 있는 한 번의 멋진 조작입니다. 잡담, 이길 것이라는 가정, 다음 판 시작, 지난 판 되짚기는 독립 클립으로 만들지 마세요. "
        "스트리머가 직후에 방금 한 조작을 다시 이야기하거나 갑자기 반응하면, 그것을 유발한 이전 조작을 찾으세요. 자막 시간은 매우 거칠 수 있으니 "
        "말없는 조작과 이어지는 자연스러운 반응에 시간을 남겨 두세요. 서로 다른 이벤트를 최대 3개 반환하고, 원본 영상의 절대 초를 사용하세요. "
        "action은 핵심 조작이 일어난 시각, reaction은 그 직후의 정산 또는 스트리머 반응 시각입니다. "
        "동작과 결과 두 시간 근거가 있는 이벤트를 우선하세요. retelling을 표시하세요: 반응이 방금 일어난 일을 나중에 이야기하는 것이면 true, 실시간 외침이면 false입니다. "
        "label은 짧은 클립 제목이며 원본 영상의 언어를 따르고, 해설이 입증하는 조작과 결과만 쓰며 반응에서 기분이나 동기를 추측하지 마세요. "
        "outcome은 match_win, milestone, action_feedback, placement, play, unclear 중 하나로 표시하세요. "
        "match_win은 전체 판의 승리를 실제로 거둔 경우에만 쓰며, 평범한 10위권·추측·일시적 선두는 해당하지 않습니다. quote는 이 구간 안의 직접 증거를 글자 그대로 인용하세요. "
        "전체 판 승리일 가능성이 있는 후보는 점수를 화면 확인으로 미루더라도 지명 자리를 남겨 두세요. "
        '반환 형식 {"events":[{"action":초,"reaction":초,"retelling":불리언,"score":0~100 정수,"outcome":"분류","quote":"원문 발언","label":"제목"}]}.'
    )
    if auto_frame_review:
        prompt += (" 근거가 있는 서로 다른 네 번째 이벤트를 추가로 지명해도 됩니다. 짧은 시간 안의 연속 처치, 위기 탈출, "
                   "긴 콤보, 전체 판 정산을 우선 살피세요. 앞뒤로 인접한 두 문장이 각각 첫 번째와 두 번째 처치를 설명할 수 있습니다.")
        prompt += (
            " 먼저 소재의 이야기 방식을 판단하세요. 자유 탐험이나 코믹 플레이는 뜻밖의 조작→즉각 반응을 우선하며, 눈에 보이는 결과가 있는 실수도 포함합니다. "
            "승패가 없어도 마찬가지입니다. 다른 장소·다른 시간에 일어난 추격이나 비슷한 조작을 합치지 마세요. 팁 해설은 구체적인 화면으로 "
            "검증할 수 있는 완전한 시연 한 번을 우선 찾으세요: 처음의 문제, 캐릭터가 취한 조작, 상태 변화 또는 다시 쓸 수 있게 된 결과. "
            "구체적인 시연 가치에 따라 지명하고, 막연한 소개나 조언뿐인 구간은 건너뛰세요. 소재 하나당 개수보다 가장 분명한 예를 우선하세요. "
            "이 두 종류의 이벤트는 kind=unexpected_reaction 또는 demonstration, 그리고 cut_start, cut_end도 함께 반환하세요. "
            "원본 영상의 절대 초로 이 설명 한 문장, 실제 조작, 바로 이어지는 결과나 한마디를 덮고 길이는 최대 target_seconds이며, "
            "다음 팁이나 장면 앞에서 끝내세요. action과 reaction은 여전히 그 이벤트의 두 시간 기준점입니다. 긴 자막을 나눈 시간은 근사치입니다. "
        )
    candidates = []
    # Partition by text volume as well as time, with neighbouring cues for events
    # that land at a partition boundary. Each call sees absolute source times.
    window = max(180, min(720, duration / 6)) if auto_frame_review else 720
    i = 0
    while i < len(rows):
        j = i + 1
        chars = len(rows[i][2])
        while (
            j < len(rows)
            and rows[j][0] - rows[i][0] < window
            and chars + len(rows[j][2]) < 16000
        ):
            chars += len(rows[j][2])
            j += 1
        chunk = rows[max(0, i - 2) : min(len(rows), j + 2)]
        answer = gh.intelligence.text_json(
            prompt,
            json.dumps(
                {
                    "cues": chunk,
                    "request": instruction,
                    "target_seconds": prefs.duration,
                },
                ensure_ascii=False,
            ),
        )
        items = answer.get("events") if isinstance(answer, dict) else None
        if not isinstance(items, list):
            raise ModelResponseInvalid("게임 해설 후보 형식이 올바르지 않습니다. 다시 시도해 주세요")
        for item in items[:4 if auto_frame_review else 3]:
            try:
                action, reaction = float(item["action"]), float(item["reaction"])
                score, label = int(item["score"]), item["label"]
                if not (
                    isinstance(label, str)
                    and label.strip()
                    and 0 <= score <= 100
                    and max(0, chunk[0][0] - prefs.duration)
                    <= action
                    <= reaction
                    <= min(duration, max(c[1] for c in chunk) + 5)
                    and reaction - action <= prefs.duration
                ):
                    continue
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            # One continuous take. Keep both anchors and spend the remaining
            # time before the decisive input and after its immediate reaction.
            spare = prefs.duration - (reaction - action)
            start = max(0, action - spare * 0.60)
            end = min(duration, reaction + spare * 0.40)
            cut_start, cut_end = item.get("cut_start"), item.get("cut_end")
            if (auto_frame_review and item.get("kind") in ("unexpected_reaction", "demonstration")
                    and type(cut_start) in (int, float) and type(cut_end) in (int, float)
                    and 0 <= cut_start <= action <= reaction <= cut_end <= duration
                    and 3 <= cut_end - cut_start <= prefs.duration):
                start, end = cut_start, cut_end
            elif item.get("retelling") is True:
                onset = gh._reaction_onset(video, action, reaction, prefs.duration)
                if onset is not None and onset < reaction:
                    start = max(0, reaction - prefs.duration, min(action, onset - 0.60 * prefs.duration))
                    end = min(duration, start + prefs.duration)
            quote, outcome = item.get("quote"), item.get("outcome")
            nearby = [
                c for c in chunk
                if c[1] >= start - 5 and c[0] <= max(reaction, end) + 5
            ]
            supported = _supported_commentary_quote(quote, nearby)
            tier = (
                gh._OUTCOME_TIER.get(outcome, 0)
                if supported and isinstance(outcome, str)
                else 0
            )
            candidates.append((tier, score, start, end, label[:120], quote if supported else "", action, reaction))
        i = j
    selected = []
    frames_allowed = auto_frame_review and gh.intelligence.source_frame_analysis_allowed()
    anchors = {}
    commentary_text = {}
    for _, _, start, end, label, quote, action, reaction in sorted(candidates, key=lambda c: (-c[0], -c[1])):
        if end <= start or any(
            min(end, s.end) - max(start, s.start)
            > 0.45 * min(end - start, s.end - s.start)
            for s in selected
        ):
            continue
        scene = Scene(id=uuid.uuid4().hex, start=start, end=end, label=label)
        if frames_allowed:
            scene.evidence = f"{label} · {quote}" if quote else label
            anchors[scene.id] = (action, reaction)
            commentary_text[scene.id] = " ".join(text for a, b, text in rows if b > start and a < end)
        selected.append(scene)
        if len(selected) == (9 if frames_allowed else 6):
            break
    if frames_allowed:
        nominated = list(selected)
        confirmed = set()
        audit = {}
        selected = gh.review_outcomes(video, selected, prefs.language, confirmed_wins=confirmed,
                                      evidence_times=anchors, commentary_selection=audit, commentary_text=commentary_text)
        selected = gh._recover_result_windows(video, rows, duration, prefs, selected, confirmed)[:6]
        if not selected and nominated:
            selected = gh._fallback_nominated_scenes(nominated, audit, limit=3)
            if selected:
                gh.logger.warning(
                    "Commentary outcome review left 0 clips; falling back to %d nominated scene(s)",
                    len(selected),
                )
        if selection_log is not None:
            final_ids = {s.id for s in selected}
            for r in audit.values():
                if r["disposition"] == "selected" and r["id"] not in final_ids:
                    r["disposition"] = "duplicate"
            for s in selected:
                if s.id not in audit:
                    audit[s.id] = dict(id=s.id, start=s.start, end=s.end, outcome="match_win",
                                       proof=s.evidence, disposition="selected")
            selection_log.extend(audit.values())
    if not selected:
        raise UserFacingError("해설에서 동작과 결과가 온전한 게임 구간을 찾지 못했습니다", code="timeline_empty")
    return [
        Draft(
            id=uuid.uuid4().hex,
            title=s.label,
            scenes=[s],
            origin="subtitle-highlight",
            language=prefs.language,
            aspect=prefs.aspect,
            subtitles=True,
            layout="crop" if prefs.aspect == "portrait" else "fit",
        ).model_dump()
        for s in selected
    ]

"""Cover brief schema, editorial planning, prompt compilation, and copy selection."""
from __future__ import annotations

import hashlib
import io
import re
from typing import Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator

Recipe = Literal["auto", "photo_focus", "culture_editorial", "tech_question", "bold_statement"]
Mode = Literal["crop_grade_text_only", "editorial_edit"]


def _cb():
    from backend.services import cover_brief

    return cover_brief


def norm(text):
    # Ignore presentation whitespace, preserve case, punctuation, numbers and lexical boundaries.
    return re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", " ".join(text.split()))


def matches(observed, approved):
    return _cb().norm(observed) == _cb().norm(approved)


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipe: Recipe = "auto"
    mode: Mode = "crop_grade_text_only"
    change_frame: bool = False
    frame_time: float | None = Field(None, ge=0, allow_inf_nan=False)
    emphasis: str = Field("", max_length=180)
    accent: str | None = Field(None, pattern=r"^#[a-fA-F0-9]{6}$")
    allow_cutout: bool = False
    allow_background_replace: bool = False


class CoverBrief(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    schema_version: int = 1
    status: Literal["ready", "needs_source_validation", "constraint_conflict"]
    issues: list[dict]
    content: dict
    source: dict
    copy_spec: dict = Field(alias="copy")
    design: dict
    permissions: dict
    export_spec: dict

    @model_validator(mode="after")
    def enforce_contract(self):
        if self.export_spec.get("width", 0) <= 0 or self.export_spec.get("height", 0) <= 0:
            raise ValueError("표지 크기가 올바르지 않습니다")
        if self.permissions["mode"] == "crop_grade_text_only" and any(
            self.permissions.get(k)
            for k in ("allow_cutout", "allow_background_replace", "allow_subject_redraw", "allow_new_objects")
        ):
            raise ValueError("원본 프레임 모드에서는 장면을 다시 그리거나 교체할 수 없습니다")
        if self.status == "ready":
            text = self.copy_spec["exact_text"]
            lines = self.copy_spec["lines"]
            if not text or (norm(" ".join(lines)) != norm(text) and "".join(lines) != text):
                raise ValueError("잠긴 문구가 지정한 줄과 일치하지 않습니다")
            for emphasis in self.copy_spec["emphasis"]:
                if not 1 <= emphasis["occurrence"] <= text.count(emphasis["text"]):
                    raise ValueError("강조어 위치가 올바르지 않습니다")
        return self


def plan(
    frame,
    *,
    title,
    strategy,
    size,
    origin,
    rows=(),
    options=None,
    centre=None,
    locked=False,
    secondary=(),
    revision=0,
    editorial_context=None,
):
    cb = _cb()
    cd = cb.cd
    opts = options or Options()
    evidence = [r for r in rows if r.get("text")]
    transcript = " ".join(r["text"] for r in evidence)
    title = title.strip()
    verified_origin = origin.get("kind") not in ("reference_cover", "style_reference", "unverified")
    cross_language = bool(
        title
        and transcript
        and bool(re.search(r"[\u3400-\u9fff]", title)) != bool(re.search(r"[\u3400-\u9fff]", transcript))
    )
    grounded = bool(title and norm(title).casefold() in norm(transcript).casefold())
    allow_ungrounded = verified_origin and (cross_language or not evidence)
    status = "ready" if title and (locked or grounded or allow_ungrounded) else "needs_source_validation"
    issues = []
    if not grounded:
        issues.append(
            dict(
                code="unverified_copy",
                severity="info" if locked else "warning",
                message="문구가 사용자에 의해 잠겨 있으며 직접 발언 근거가 없습니다" if locked else "현재 구간의 발언 근거가 없습니다",
            )
        )
    chinese = bool(re.search(r"[\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]", title))
    question = title.endswith(("?", "？"))
    recipe = opts.recipe
    if recipe == "auto":
        if question:
            recipe = "tech_question"
        elif not chinese and len(title.split()) > 1:
            recipe = "bold_statement"
        elif re.search("创作|舞|自由|经历|文化|表演|烤肉|演员|故乡", title):
            recipe = "culture_editorial"
        else:
            recipe = "photo_focus"
    emphasis = opts.emphasis
    if emphasis and emphasis not in title:
        status = "constraint_conflict"
        issues.append(dict(code="emphasis_absent", severity="error", message="강조어가 잠긴 제목에 없습니다"))
    if not emphasis:
        contrast = re.split(r"[,，。；]|\bbut\b|而是", title)
        if len(contrast) > 1 and contrast[-1].strip():
            emphasis = contrast[-1].strip()
        elif not chinese:
            words = re.findall(r"[\w’-]+", title)
            emphasis = max((w for w in words if len(w) > 3), key=len, default="")
        else:
            emphasis = next(
                (w for w in ("创作过程", "自由", "骨子里", "装傻", "最好", "烤肉店") if w in title),
                "",
            )
    strict = opts.mode == "crop_grade_text_only"
    if origin.get("kind") in ("reference_cover", "style_reference", "unverified"):
        status = "needs_source_validation"
        issues.append(
            dict(
                code="source_unverified",
                severity="error",
                message="참고 사례로는 현재 구간의 주체 신원을 증명할 수 없습니다",
            )
        )
    if min(size) <= 0:
        raise ValueError("표지 크기가 올바르지 않습니다")
    geometry = {}
    if frame:
        detected, _, _ = cd._face_and_sharpness(frame, geometry)
        if detected is not None:
            centre = detected
    w, h = size
    photo = Image.open(io.BytesIO(frame)) if frame else None
    side = (
        "right"
        if centre is not None and centre < 0.46
        else "left"
        if centre is not None and centre > 0.54
        else "bottom"
    )
    layout = "bottom" if h > w else side
    if recipe == "culture_editorial" and w >= h and side == "bottom":
        layout = "left" if (centre or 0.5) >= 0.48 else "right"
    palette = {
        "culture_editorial": ("#FFF2DA", "#F7C86A"),
        "tech_question": ("#FAFAF8", "#FF866B"),
        "bold_statement": ("#FFF8E9", "#FFD54C"),
        "photo_focus": ("#FFF9F0", "#9EDBCF"),
    }[recipe]
    scene_color = None
    if photo:
        preview = photo.convert("RGB").resize((24, 16), Image.Resampling.BOX)
        zone = {"left": (0, 0, 10, 16), "right": (14, 0, 24, 16), "bottom": (0, 10, 24, 16)}[layout]
        scene_color = preview.crop(zone).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        red, green, blue = scene_color
        if recipe == "tech_question" and red - blue > 8:
            palette = (palette[0], "#A7F0E0")
        elif recipe == "bold_statement" and blue - red > 12:
            palette = (palette[0], "#FFD694")
        elif recipe == "culture_editorial" and green >= red:
            palette = (palette[0], "#FFD994")
    direction = None
    if editorial_context and frame and status == "ready":
        from backend.services import cover_planner

        editorial = cover_planner.bound(frame, origin, dict(editorial_context, title=title), rows)
        origin = dict(origin, editorial_plan=editorial)
        if editorial["status"] == "planned":
            direction = editorial["direction"]
            layout = direction["text_zone"]
            palette = (palette[0], direction["accent"])
            emphasis = opts.emphasis or direction["emphasis"]
    path = cb.typeface(recipe, chinese)
    if recipe == "culture_editorial" and path == cd.FONT:
        issues.append(
            dict(
                code="serif_unavailable",
                severity="warning",
                message="이 컴퓨터에 송체가 설치되어 있지 않아 번들 글꼴을 사용합니다",
            )
        )
    safe = 0.07
    source = {
        **origin,
        **geometry,
        "frame_sha256": hashlib.sha256(frame).hexdigest() if frame else None,
        "role": origin["kind"]
        if origin.get("kind") in ("reference_cover", "style_reference")
        else "subject_reference",
        "size": list(photo.size) if photo else None,
        "text_region_rgb": scene_color,
        "centre": centre,
    }
    content = dict(
        angle=title if grounded else None,
        claim_type="question" if question else "statement",
        evidence_status="verified" if grounded else "user_locked" if locked else "insufficient",
        evidence=evidence,
    )
    brief = CoverBrief(
        status=status,
        issues=issues,
        source=source,
        content=content,
        copy_spec=dict(
            mode="locked" if locked else "extractive",
            exact_text=title,
            lines=direction["lines"] if direction else title.splitlines(),
            line_breaks_locked=bool(direction) or "\n" in title,
            emphasis=[dict(text=emphasis, occurrence=1)] if emphasis else [],
            language="zh" if chinese else "en",
            secondary_text=list(filter(None, secondary)),
            show_nameplate=False,
        ),
        design=dict(
            recipe=recipe,
            layout=layout,
            font_family=path.name,
            palette=dict(text=palette[0], accent=opts.accent or palette[1], background="source"),
            emphasis_method="text_color",
            composition_intent={
                "left": "인물은 오른쪽, 글자는 왼쪽에 배치",
                "right": "인물은 왼쪽, 글자는 오른쪽에 배치",
                "bottom": "위쪽 주체는 그대로 두고 아래쪽 어두운 부분에 글자 배치",
            }[layout],
            protected_regions=["face", "eyes", "gesture"],
            revision=revision,
            rationale=dict(
                typography={
                    "photo_focus": "짧은 제목으로 사진 화면의 주종 관계를 유지",
                    "culture_editorial": "서사형 제목에 세리프 획을 사용",
                    "tech_question": "촘촘한 제목 위계로 질문과 한정어를 유지",
                    "bold_statement": "좁은 굵은 글꼴로 긴 영어 단어를 온전히 수용",
                }[recipe],
                emphasis="사용자 지정" if opts.emphasis else "승인된 문구에서 전환부나 핵심 구절을 선택",
                framing="감지된 얼굴 위치에 따름" if geometry else "신뢰할 만한 얼굴이 감지되지 않아 하단 여백을 우선",
            ),
        ),
        permissions=dict(
            mode=opts.mode,
            preserve_identity=True,
            preserve_expression=True,
            preserve_pose=True,
            preserve_clothing=True,
            allow_cutout=not strict and opts.allow_cutout,
            allow_background_replace=False,
            allow_new_objects=False,
            allow_subject_redraw=False,
        ),
        export_spec=dict(
            strategy_id=strategy,
            width=w,
            height=h,
            safe_margins=dict(left=safe, right=safe, top=0.06, bottom=0.08),
        ),
    )

    if direction:
        brief.design["composition_intent"] = direction["composition"]
        brief.design["rationale"].update(
            typography=direction["typography"],
            framing=direction["reason"],
            color=direction["color_reason"],
        )
    if frame and brief.status == "ready":
        try:
            brief.design["typesetting"] = cb._measure(brief)
        except ValueError as error:
            if opts.mode == "editorial_edit":
                brief.issues.append(dict(code="local_typesetting", severity="warning", message=str(error)))
            else:
                brief.status = "constraint_conflict"
                brief.issues.append(dict(code="typesetting", severity="error", message=str(error)))
    return brief


def compile_prompt(b):
    design, copy, spec = b.design, b.copy_spec, b.export_spec
    direction = {
        "photo_focus": "인물 인터뷰의 시각적 중심은 말하는 순간의 표정입니다. 인물의 시선을 따라 현장의 어두운 부분이나 조용한 배경에 제목을 배치해, 독자가 눈빛에서 문장 전체로 자연스럽게 읽어 가게 하세요. 제목은 획이 꽉 찬 굵은 고딕으로, 글자 묶음은 촘촘하게, 강조는 뚜렷하게 하세요.",
        "tech_question": "질문의 도입부와 정말 답하고 싶어지는 뒷부분의 경중을 나누고, 촘촘한 굵은 고딕으로 질문을 받치세요. 인물의 표정이 질문과 어울리게 하고, 의문 표현과 한정어를 유지하세요.",
        "culture_editorial": "현장의 빛과 색을 유지하고, 눈빛이나 원래의 손동작이 이야기를 끌어내게 하세요. 제목은 굵기 변화가 있는 세리프체로 장면의 여백을 따라 펼치고, 강조색은 주제를 담은 구절에 두세요.",
        "bold_statement": "단단하고 좁은 굵은 글꼴로 주장 전체를 담고 강조는 핵심 구절에 두세요. 긴 단어와 부정어를 유지해, 원래의 자세와 글자가 썸네일에서도 알아볼 수 있게 하세요.",
    }[design["recipe"]]
    planned = b.source.get("editorial_plan") or {}
    if planned.get("status") == "planned":
        shot = planned["direction"]
        direction = "\n".join(
            [
                f"이 프레임의 주체와 방향: {shot['subject']}",
                f"프레이밍 경계: {shot['crop_boundary']}",
                f"글자 영역 {shot['text_zone']}. 구도와 읽기 순서: {shot['composition']}",
                f"글꼴과 줄 간 위계: {shot['typography']}",
                f"색상 근거: {shot['color_reason']}",
            ]
        )
    elif b.source.get("editorial_plan"):
        direction += (
            f" 이 프레임의 레이아웃 근거: {design['composition_intent']}."
            f"글꼴 선택: {design['rationale']['typography']}."
            "사진에 보이는 주체 경계를 촬영 잘림선으로 삼고, 실제 화면에 맞춰 미세 조정하며 원래 현장의 명암을 유지하세요."
        )
    regions = design.get("protected_regions", [])
    framing = ["참고 이미지의 주체, 옷차림, 표정, 동작, 원래 현장의 조명을 그대로 따르세요."]
    if "visible_shoulders_and_chest" in regions:
        framing.append(
            "원본을 이미 잘라 둔 상반신 사진으로 취급하세요. 정수리가 온전하고 양 어깨가 보이며, 가슴은 입력 사진 아래쪽 가장자리에서 끝납니다. 이 아래쪽 가장자리를 촬영 잘림선으로 삼고, 그 아래는 현장에서 가져온 어두운 색만 종이 면으로 쓰며 그 위에 옷 윤곽을 이어 그리지 마세요. 몸통, 소매, 팔, 옷 주름을 아래로 이어 그리는 것은 엄금합니다."
        )
    if "right_look_room" in regions:
        framing.append(
            "인물은 왼쪽으로 치우치게 두고 머리끝을 지키되, 머리 위 빈 공간은 눈에서 눈썹까지 정도의 가는 띠로 줄이세요. 오른쪽 제목의 첫 줄은 시선의 연장선 위, 눈과 비슷한 높이에 놓습니다. 얼굴의 가장 오른쪽 윤곽에서 첫 글자까지 주 제목 글자 폭의 절반을 비우고, 마지막 글자에서 화면 오른쪽 가장자리까지도 최소 글자 폭의 절반을 비우세요. 판면이 빠듯하면 제목 전체를 좁은 글꼴로 적당히 줄이되 얼굴 옆에 두세요."
        )
    framing.append("화면 밖의 손, 손가락, 몸, 소품을 덧그리지 마세요. 프레이밍으로 원본 가장자리의 로고를 피해 네 모서리를 깨끗하게 하고, 모서리 로고를 옮기거나 복제하지 마세요.")
    allowed = ["자르기, 조광, 글자 배치"]
    if b.permissions["allow_cutout"]:
        allowed.append("실제 윤곽을 따라 누끼 가능")
    framing.append(
        "원본 사진의 방향대로 프레이밍하고 코끝, 귀, 양 어깨, 보이는 양손의 상대 위치를 유지하세요. 좌우 반전, 고개 돌리기, 원본 가장자리 밖의 소매·몸통·손가락 덧그리기는 안 됩니다. "
        "원래 현장과 알아볼 수 있는 사물의 배열을 유지하세요. 판면에 들어가지 않으면 제목 글자 크기, 여백, 자르기를 조정하고, 글자를 넣으려고 인물이나 배경을 다시 만들지 마세요. 이 제약은 구도 제안보다 우선합니다."
    )
    palette = design["palette"]
    emphasis = ", ".join(e["text"] for e in copy["emphasis"])
    color = f"제목 기본색 {palette['text']}."
    if emphasis:
        color += f"「{emphasis}」를 하나의 완전한 글자 묶음으로 보고, 같은 단색 {palette['accent']}로 모든 글자 형태를 한 번에 채우세요. 묶음 안에 기본색을 섞거나 그라데이션을 쓰지 말고, 나머지 글자는 기본색을 유지하세요."
    wording = copy["lines"] if copy.get("line_breaks_locked") else [copy["exact_text"]]
    type_direction = "글자는 인쇄 잉크처럼 평평하고 날카로운 가장자리로 처리하고, 바탕은 고르게 어두운 부분을 고르세요. 톤을 눌러야 하면 배경 전체의 명도를 조정하고 글자 가장자리 주변은 인접한 바탕과 일치시키세요. 흰색 광륜, 안개 같은 흰 바탕, 외곽선, 그림자는 금지입니다."
    if (
        planned.get("status") != "planned"
        and copy.get("line_breaks_locked")
        and len(wording) == 2
        and b.content.get("claim_type") == "question"
    ):
        type_direction += "문장 끝에 주어진 줄바꿈을 엄격히 따르세요. 첫 줄은 Regular 400에 해당하는 보통 굵기로 글자 높이를 둘째 줄의 약 3분의 2로 하고, 둘째 줄은 좁은 고딕 Heavy 900으로 두툼하게 하며 문장부호와 마지막 단어는 같은 크기·같은 기준선에 두세요. 두 줄은 왼쪽 정렬하고 끝의 물음표가 화면 안에 온전히 들어오게 하세요."
    return "\n".join(
        [
            f"제공된 실제 영상 프레임을 유일한 사진 소재로 삼아, 글자가 배치된 게시 가능한 {spec['width']}×{spec['height']} 표지를 바로 전달하세요.",
            direction,
            "".join(framing),
            "위 구도에 따라 대상 화면비 안에서 프레이밍하고 글자를 배치하세요. 휴대폰 목록 크기로 줄여도 주체와 제목이 한눈에 읽혀야 하며, 사방에 테두리를 두른 작은 사진, 독립된 큰 제목 막대, 장식용 외곽선은 피하세요.",
            color,
            type_direction,
            "허용되는 편집: " + ", ".join(allowed) + ". 화면에는 아래 승인된 문구가 한 번만 나와야 하며 원래 글자, 숫자, 문장부호를 유지하세요:",
            *wording,
            *copy["secondary_text"],
        ]
    )


def join_lines(lines):
    return (" " if any(re.search("[A-Za-z]", v) for v in lines) else "").join(lines)


def choose_copy(proposed, rows, locked):
    """A publication title is a planning hint. Only extract literal, contiguous speech on automatic jobs."""
    if locked or not rows:
        return proposed
    transcript = " ".join(row["text"] for row in rows)
    if proposed and norm(proposed).casefold() in norm(transcript).casefold():
        return proposed
    if proposed and bool(re.search(r"[\u3400-\u9fff]", proposed)) != bool(re.search(r"[\u3400-\u9fff]", transcript)):
        return proposed
    parts = [s.strip(" >") for s in re.split(r"(?<=[。！？.!?])\s*|\s*>>\s*", transcript) if s.strip(" >")]
    if not parts:
        return proposed
    keywords = set(re.findall(r"[\w]{3,}|[\u3400-\u9fff]", proposed.casefold()))
    candidates = [p for p in parts if 3 <= len(p) <= 94]
    if not candidates:
        return proposed
    return max(
        candidates,
        key=lambda p: (
            sum(word in p.casefold() for word in keywords),
            -abs(len(p) - 30),
        ),
    )


def compat_prompt(strategy, lines, subtitle="", badge=""):
    cb = _cb()
    brief = cb.plan(
        None,
        title=cb.join_lines(lines),
        strategy=strategy,
        size=cb.cd.size_for(strategy),
        locked=True,
        origin=dict(kind="unspecified"),
        secondary=[subtitle, badge],
        options=Options(mode="editorial_edit"),
    )
    return cb.compile_prompt(brief)


def selected_candidate(video, source, at):
    from backend.services.cover import extract_frame_jpeg

    candidates = source.get("candidates", [])
    match = next((c for c in candidates if c["time"] == at), None)
    if match is None:
        raise ValueError("후보 장면이 바뀌었습니다. 새로 고친 뒤 다시 시도해 주세요")
    frame = extract_frame_jpeg(video, at_sec=at, max_width=1920)
    if match.get("frame_sha256") and match["frame_sha256"] != hashlib.sha256(frame).hexdigest():
        raise ValueError("후보 장면이 바뀌었습니다. 새로 고친 뒤 다시 시도해 주세요")
    source.update(source_timestamp_sec=at, selection_reason="사용자가 고른 구간 안의 후보 장면")
    return frame, match["centre"]

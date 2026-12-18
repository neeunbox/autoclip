"""Cover generation execution, fidelity retry loop, audit recording, and atomic persistence."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import uuid
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone

from PIL import Image

from backend.core.llm_telemetry import sanitize_model

logger = logging.getLogger("backend.services.cover_brief")


def _cb():
    from backend.services import cover_brief

    return cover_brief


def fingerprint(b, provider, model):
    data = [_cb().VERSION, b.model_dump(by_alias=True), provider, model]
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def record(b, *, method, check, provider="", model="", prompt=None, reason=None, transform=None):
    cb = _cb()
    return dict(
        schema_version=1,
        prompt_version=cb.VERSION,
        brief=b.model_dump(by_alias=True),
        prompt=prompt,
        provider=provider,
        model=sanitize_model(model) if model else "",
        export_spec=b.export_spec,
        fingerprint=cb.fingerprint(b, provider, model),
        result=method,
        validation="unavailable" if method == "model" else check,
        checks=dict(
            text=check,
            dimensions="passed" if method != "failed" else "unavailable",
            source_pixels="passed" if method == "local_design" else "unavailable",
            typography="passed" if transform else "unavailable",
            selected_face_geometry="passed" if transform and b.source.get("face_box") else "unavailable",
            editorial_identity="unavailable" if method == "model" else "not_applicable",
        ),
        visual_review="pending",
        fallback_reason=reason,
        transform=transform,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def begin(key):
    from backend.services.studio import store

    with store.lock:
        token = uuid.uuid4().hex
        _cb().atomic(key.with_suffix(".request"), token.encode())
        return token


@contextmanager
def commit(key, token):
    from backend.services.studio import store

    with store.lock:
        if key.with_suffix(".request").read_text() != token:
            raise ValueError("표지 요청이 새 버전으로 대체되었습니다")
        yield


class Rejected(ValueError):
    def __init__(self, message, audit):
        super().__init__(message)
        self.audit = audit


def record_rejection(path, token, rejection):
    cb = _cb()
    with cb.commit(path, token):
        cb.atomic(
            path.with_suffix(".last-failure.json"),
            json.dumps(
                dict(rejection.audit, request_id=token, previous_preserved=True),
                ensure_ascii=False,
            ).encode(),
        )
        logger.warning(
            "Cover model rejected: file=%s provider=%s model=%s attempts=%d fallback_reason=%s",
            path.name,
            rejection.audit.get("provider") or "",
            rejection.audit.get("model") or "",
            int(rejection.audit.get("attempts") or 0),
            rejection.audit.get("fallback_reason"),
        )


def atomic(path, data):
    tmp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(data)
        _cb().os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _repair_prompt(b, fidelity, layout):
    aspect_names = {
        "identity": "인물 신원 또는 이목구비",
        "hands": "원본 프레임 밖의 손 또는 바뀐 손동작",
        "pose": "자세",
        "orientation": "인물 방향",
        "facing": "인물 방향",
        "body_boundary": "원본 프레임을 벗어난 몸통 또는 소매",
        "background": "현장 배경",
    }
    issues = [
        aspect_names[key]
        for key in dict.fromkeys(fidelity.get("changed", []) + fidelity.get("uncertain", []))
        if key in aspect_names
    ]
    observations = fidelity.get("observations") or {}
    left, top, right, bottom = layout.bbox_pct
    instructions = [
        "게시 가능한 완성형 사진 표지를 바로 제작하세요. 유일한 입력 사진이 최종 표지의 사진 원본입니다. "
        "원본 사진을 잠긴 사진 레이어로 취급하고 현장의 질감·조명·옷·얼굴 디테일을 유지하세요. 같은 사진을 비율 그대로 잘라 화면비에 맞추고, "
        "주체의 방향과 사진 아래쪽 가장자리를 유지하세요. 가슴 위 샷을 멀리 당겨 상반신 샷으로 만들면 안 됩니다. 공간이 부족하면 단색 타이포 여백 띠를 쓰고, 사진 영역은 원본 프레임 경계에서 멈추세요.",
        "현장 대조 요점: "
        + ", ".join(issues)
        + "。"
        "보이는 얼굴과 팔 가장자리, 인물 뒤에서 대응되는 사물을 알아보고 그대로 유지하세요. 조명을 다시 넣거나 선명화하거나 grain·아트 필터를 덧씌우지 마세요.",
        "승인된 제목: " + b.copy_spec["exact_text"],
        f"화면비 {b.export_spec['width']}×{b.export_spec['height']}. 제목 글자 범위는 대략 가로 {left:g}%~{right:g}%, "
        f"세로 {top:g}%~{bottom:g}%입니다. 정렬 방식은 {layout.align}. 아래 줄 순서대로 글자를 배치하고 위계와 줄 간격을 유지하세요:",
    ]
    for i, line in enumerate(layout.lines, 1):
        instructions.append(
            f"{i}번째 줄 「{line.text}」 굵기 {line.weight}, 글자 높이는 화면 높이의 약 {line.height_pct:g}%, 기본색 {line.color}."
        )
    if layout.emphasis:
        instructions.append(f"「{layout.emphasis}」 전체에 {layout.emphasis_color}를 쓰고 원래 줄바꿈을 유지하세요.")
    if isinstance(observations.get("reference_hands"), int):
        instructions.append(f"원본 프레임에 손이 {observations['reference_hands']}개 보입니다. 손, 손가락, 소매, 몸통을 늘리지 마세요.")
    if b.copy_spec["secondary_text"]:
        instructions.append("승인된 보조 문구: " + " / ".join(b.copy_spec["secondary_text"]))
    instructions.append("위 제목이 들어간 완성본 한 장을 바로 전달하세요. 레이아웃 수치와 촬영 설명은 화면 안에 나타나지 않게 하세요.")
    return "\n".join(instructions)


def make(b, frame, cfg, *, can_send, generate, check, previous=False, allow_model=True):
    """Both producers use this decision, including the bounded edit retry and the same-frame fallback."""
    from backend.core.image_providers import ImageError, ImageRequest
    from backend.services import cover_fidelity

    cb = _cb()
    if not frame or hashlib.sha256(frame).hexdigest() != b.source["frame_sha256"]:
        raise ValueError("실제 참조 이미지가 디자인 브리프와 일치하지 않습니다")
    spec = b.export_spec
    size = (spec["width"], spec["height"])
    prompt = None
    reason = None
    verify = None
    attempts = 0
    comparisons = []
    layout_reference = None
    if b.status == "constraint_conflict":
        raise ValueError(b.issues[-1]["message"])
    if b.status == "needs_source_validation":
        if previous:
            raise ValueError("문구 출처가 없어 기존 표지를 유지했습니다")
        if b.source.get("kind") in ("style_reference", "reference_cover", "unverified"):
            raise ValueError("원본 소재 확인이 필요하여 참고 사례를 표지로 사용할 수 없습니다")
        return cb.fit_model(frame, size), cb.record(
            b, method="source_frame", check="unavailable", reason=b.status
        )
    if b.permissions["mode"] == "editorial_edit":
        if not allow_model:
            if not can_send:
                reason = "frame_sending_disabled"
            elif not (cfg.enabled and cfg.configured):
                reason = "image_service_unavailable"
        elif can_send and cfg.enabled and cfg.configured:
            prompt = cb.compile_prompt(b)
            req = ImageRequest(
                prompt=prompt,
                width=size[0],
                height=size[1],
                reference=frame,
                model=cfg.model,
            )
            for _ in range(2):
                attempts += 1
                try:
                    image = generate(req)
                    data = cb.fit_model(image, size)
                    fidelity = cover_fidelity.compare(frame, image, layout_reference)
                    comparisons.append(fidelity)
                    verify = None
                    if fidelity["status"] != "passed":
                        reason = "subject_changed" if fidelity["status"] == "failed" else "fidelity_unavailable"
                        if fidelity.get("changed") == ["title_layout"]:
                            reason = "cover_layout_changed"
                        if fidelity.get("changed") == ["photo_quality"]:
                            reason = "cover_photo_degraded"
                        if attempts == 1 and (fidelity.get("changed") or fidelity.get("uncertain")):
                            layout = cover_fidelity.read_title_layout(image, b.copy_spec["exact_text"])
                            if layout is None:
                                fidelity["title_layout_read"] = "unavailable"
                                break
                            fidelity["title_layout_read"] = layout.model_dump()
                            layout_reference = image
                            req = replace(req, prompt=_repair_prompt(b, fidelity, layout))
                            continue
                        break
                    verify = check(
                        data,
                        [b.copy_spec["exact_text"], *b.copy_spec["secondary_text"]],
                    )
                except (ImageError, OSError) as exc:
                    reason = (
                        "unsupported_edit"
                        if getattr(exc, "unsupported_edit", False)
                        else "image_service_unavailable"
                    )
                    break
                if verify is True:
                    audit = cb.record(
                        b,
                        method="model",
                        check="passed",
                        provider=cfg.provider,
                        model=cfg.model,
                        prompt=req.prompt,
                    )
                    audit.update(
                        attempts=attempts,
                        model_original_sha256=fidelity["candidate_sha256"],
                        model_fidelity=fidelity,
                        fidelity_attempts=comparisons,
                    )
                    audit["checks"]["editorial_identity"] = "passed"
                    audit["_original_bytes"] = image
                    return data, audit
                reason = "text_unavailable" if verify is None else "text_mismatch"
                if verify is None or attempts == 2:
                    break

                req = replace(
                    req,
                    prompt=prompt + "\n이전 버전의 글자를 바로잡으세요. 승인된 문구와 글자 단위로 대조하고 중복·추가 글자를 제거하세요.",
                )
            prompt = req.prompt if attempts == 2 else prompt
        else:
            reason = "frame_sending_disabled" if not can_send else "image_service_unavailable"
    local_layout_missing = not b.design.get("typesetting")
    reviewed_repair = len(comparisons) == 2 and comparisons[0]["status"] != "passed"
    if previous and (local_layout_missing or (attempts and not reviewed_repair)):
        audit = cb.record(
            b,
            method="failed",
            check="passed" if verify is True else "unavailable" if verify is None else "failed",
            provider=cfg.provider,
            model=cfg.model,
            prompt=prompt,
            reason=reason,
        )
        audit.update(
            attempts=attempts,
            model_fidelity=comparisons[-1] if comparisons else None,
            fidelity_attempts=comparisons,
        )
        raise Rejected(
            "모델 결과가 검증을 통과하지 못해 기존 표지를 유지했습니다" if attempts else "원본 프레임에서 조판할 수 없어 기존 표지를 유지했습니다", audit
        )
    if local_layout_missing:
        audit = cb.record(
            b,
            method="source_frame",
            check="unavailable",
            reason=reason or "local_typesetting",
            prompt=prompt,
            provider=cfg.provider if attempts else "",
            model=cfg.model if attempts else "",
        )
        audit.update(
            attempts=attempts,
            model_fidelity=comparisons[-1] if comparisons else None,
            fidelity_attempts=comparisons,
        )
        return cb.fit_model(frame, size), audit
    image, transform = cb.render(frame, b)
    audit = cb.record(
        b,
        method="local_design",
        check="passed",
        transform=transform,
        reason=reason,
        prompt=prompt,
        provider=cfg.provider if attempts else "",
        model=cfg.model if attempts else "",
    )
    audit.update(
        attempts=attempts,
        model_fidelity=comparisons[-1] if comparisons else None,
        fidelity_attempts=comparisons,
        model_text_validation=("failed" if verify is False else "unavailable") if attempts else None,
    )
    return image, audit


def stored_path(meta_path, legacy, field="artifact"):
    try:
        name = json.loads(meta_path.read_text(encoding="utf-8")).get(field, "")
        if isinstance(name, str) and re.fullmatch(r"[a-f0-9]{32}-(cover|frame)\.jpg", name):
            return meta_path.parent / "versions" / name
    except (FileNotFoundError, ValueError, AttributeError):
        pass
    return legacy


def save(meta_path, token, data, frame, metadata):
    cb = _cb()
    with cb.commit(meta_path, token):
        versions = meta_path.parent / "versions"
        versions.mkdir(exist_ok=True)
        img_name, frame_name = token + "-cover.jpg", token + "-frame.jpg"
        metadata = dict(metadata)
        original = metadata.pop("_original_bytes", None)
        if original is not None:
            extension = Image.open(io.BytesIO(original)).format.lower()
            metadata["model_original_file"] = f"{token}-original.{extension}"
            cb.atomic(versions / metadata["model_original_file"], original)
        cb.atomic(versions / img_name, data)
        cb.atomic(versions / frame_name, frame)
        cb.atomic(
            meta_path,
            json.dumps(
                dict(
                    metadata,
                    request_id=token,
                    result_version=token,
                    artifact=img_name,
                    reference_file=frame_name,
                ),
                ensure_ascii=False,
            ).encode(),
        )
        logger.info(
            "Cover artifact saved: file=%s result=%s provider=%s model=%s attempts=%d fallback_reason=%s",
            meta_path.name,
            metadata.get("result") or "",
            metadata.get("provider") or "",
            metadata.get("model") or "",
            int(metadata.get("attempts") or 0),
            metadata.get("fallback_reason"),
        )

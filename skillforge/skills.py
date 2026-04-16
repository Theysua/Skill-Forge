from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .io import read_json, write_json
from .models import ExecutionTrace, Sample, Skill


MARKER_CANDIDATES = [
    "invoice",
    "vendor",
    "supplier",
    "total",
    "amount due",
    "order",
    "tracking",
    "waybill",
    "receipt",
    "confirmation",
]


class SkillStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.mkdir(parents=True, exist_ok=True)

    def load_all(self) -> list[Skill]:
        skills = []
        for path in sorted(self.path.glob("*.json")):
            skills.append(Skill.from_dict(read_json(path)))
        return skills

    def save(self, skill: Skill) -> None:
        write_json(self.path / f"{skill.skill_id}.json", skill.to_dict())

    def clear(self) -> None:
        for path in self.path.glob("*.json"):
            path.unlink()


def match_skill(sample: Sample, skills: list[Skill]) -> Skill | None:
    ranked: list[tuple[float, Skill]] = []
    for skill in skills:
        if skill.task_type != sample.task_type:
            continue
        marker_score = marker_overlap(sample.content, skill.required_markers)
        group_bonus = 0.1 if sample.group in skill.applicable_groups else 0.0
        score = marker_score + group_bonus + skill.confidence
        if marker_score > 0:
            ranked.append((score, skill))
    if not ranked:
        return None
    return sorted(ranked, key=lambda item: item[0], reverse=True)[0][1]


def distill_skill(sample: Sample, target_schema: dict, trace: ExecutionTrace) -> Skill:
    fields = list(target_schema.get("fields", []))
    markers = infer_markers(sample.content)
    basis = f"{sample.task_type}:{','.join(fields)}:{','.join(markers)}"
    skill_id = "skill_" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:10]
    return Skill(
        skill_id=skill_id,
        name=f"{sample.task_type} extractor for {', '.join(fields)}",
        task_type=sample.task_type,
        applicable_groups=[sample.group],
        required_markers=markers,
        input_requirements=[
            "Unstructured text must be OCR-readable or plain text.",
            "Target schema must declare a fields list.",
        ],
        output_schema=target_schema,
        key_steps=[
            "Identify document markers and field labels.",
            "Extract values with parser patterns.",
            "Normalize currency and date-like values.",
            "Validate every expected schema field.",
        ],
        failure_guards=[
            "Fall back to fresh execution when required markers are absent.",
            "Treat missing required fields as direct skill failure.",
            "Do not reuse skill across task types.",
        ],
        confidence=confidence_from_trace(trace),
        source_task_ids=[sample.task_id],
    )


def merge_or_save(store: SkillStore, new_skill: Skill) -> Skill:
    existing = {skill.skill_id: skill for skill in store.load_all()}
    if new_skill.skill_id in existing:
        old = existing[new_skill.skill_id]
        old.source_task_ids = sorted(set(old.source_task_ids + new_skill.source_task_ids))
        old.applicable_groups = sorted(set(old.applicable_groups + new_skill.applicable_groups))
        old.confidence = min(1.0, max(old.confidence, new_skill.confidence) + 0.03)
        store.save(old)
        return old
    store.save(new_skill)
    return new_skill


def infer_markers(content: str) -> list[str]:
    lowered = content.lower()
    markers = [marker for marker in MARKER_CANDIDATES if marker in lowered]
    if markers:
        return markers[:4]
    words = re.findall(r"[a-zA-Z]{5,}", lowered)
    return sorted(set(words))[:3]


def marker_overlap(content: str, markers: list[str]) -> float:
    if not markers:
        return 0.0
    lowered = content.lower()
    hits = sum(1 for marker in markers if marker.lower() in lowered)
    return hits / len(markers)


def confidence_from_trace(trace: ExecutionTrace) -> float:
    if trace.failures:
        return 0.2
    return 0.55 + min(0.25, len(trace.steps) * 0.03)

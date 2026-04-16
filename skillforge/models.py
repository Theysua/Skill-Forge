from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


JsonDict = dict[str, Any]


@dataclass(frozen=True)
class Sample:
    task_id: str
    group: str
    task_type: str
    description: str
    schema_path: str
    content: str
    expected: JsonDict
    failure_point: str | None = None

    @classmethod
    def from_dict(cls, data: JsonDict) -> "Sample":
        return cls(
            task_id=str(data["task_id"]),
            group=str(data["group"]),
            task_type=str(data["task_type"]),
            description=str(data["description"]),
            schema_path=str(data["schema_path"]),
            content=str(data["content"]),
            expected=dict(data.get("expected", {})),
            failure_point=data.get("failure_point"),
        )


@dataclass
class ExecutionTrace:
    input_summary: str
    steps: list[str]
    tools: list[str]
    failures: list[str]
    final_path: str
    output: JsonDict


@dataclass
class Skill:
    skill_id: str
    name: str
    task_type: str
    applicable_groups: list[str]
    required_markers: list[str]
    input_requirements: list[str]
    output_schema: JsonDict
    key_steps: list[str]
    failure_guards: list[str]
    confidence: float
    source_task_ids: list[str] = field(default_factory=list)
    reuse_count: int = 0
    success_count: int = 0

    def to_dict(self) -> JsonDict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: JsonDict) -> "Skill":
        return cls(
            skill_id=str(data["skill_id"]),
            name=str(data["name"]),
            task_type=str(data["task_type"]),
            applicable_groups=list(data.get("applicable_groups", [])),
            required_markers=list(data.get("required_markers", [])),
            input_requirements=list(data.get("input_requirements", [])),
            output_schema=dict(data.get("output_schema", {})),
            key_steps=list(data.get("key_steps", [])),
            failure_guards=list(data.get("failure_guards", [])),
            confidence=float(data.get("confidence", 0.0)),
            source_task_ids=list(data.get("source_task_ids", [])),
            reuse_count=int(data.get("reuse_count", 0)),
            success_count=int(data.get("success_count", 0)),
        )


@dataclass
class TaskLog:
    task_id: str
    sample_group: str
    task_type: str
    target_schema: str
    matched_existing_skill: bool
    matched_skill_id: str | None
    direct_success: bool
    failure_reason: str | None
    fell_back_to_fresh_execution: bool
    final_success: bool
    token_cost: int
    step_count: int
    human_corrections: int
    generated_new_skill: bool
    new_skill_summary: str | None
    called_again_later: bool = False

    def to_dict(self) -> JsonDict:
        return asdict(self)


def repo_path(*parts: str) -> Path:
    return Path(__file__).resolve().parents[1].joinpath(*parts)

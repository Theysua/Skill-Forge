from __future__ import annotations

from pathlib import Path

from .executor import execute_fresh, execute_with_skill
from .io import append_jsonl, load_samples, read_json
from .models import TaskLog
from .skills import SkillStore, distill_skill, match_skill, merge_or_save


VALID_MODES = {"memory", "manual_skill", "auto_skill"}


def run_experiment(
    mode: str,
    samples_dir: Path,
    skill_dir: Path,
    log_path: Path,
    manual_skill_path: Path | None = None,
    reset_skills: bool = False,
) -> list[TaskLog]:
    if mode not in VALID_MODES:
        raise ValueError(f"Unknown mode: {mode}")

    samples = load_samples(samples_dir)
    store = SkillStore(skill_dir)
    if reset_skills:
        store.clear()
    if mode == "manual_skill" and manual_skill_path:
        load_manual_skills(store, manual_skill_path)

    logs: list[TaskLog] = []
    for sample in samples:
        target_schema = read_json(Path(sample.schema_path))
        # Group A is the cold-start baseline. It can generate skills, but reuse is
        # only measured on B/C so the cost comparison stays meaningful.
        allow_reuse = sample.group != "A"
        matched_skill = None if mode == "memory" or not allow_reuse else match_skill(sample, store.load_all())
        direct_success = False
        failure_reason = None
        fell_back = False
        generated_skill = False
        new_skill_summary = None
        token_cost = 0

        if matched_skill:
            matched_skill.reuse_count += 1
            skill_trace = execute_with_skill(sample, matched_skill)
            direct_success = not skill_trace.failures
            token_cost += estimate_trace_cost(skill_trace, skill=True)
            if direct_success:
                matched_skill.success_count += 1
                store.save(matched_skill)
                final_success = True
                step_count = len(skill_trace.steps)
                human_corrections = 0
            else:
                store.save(matched_skill)
                failure_reason = ";".join(skill_trace.failures)
                fell_back = True
                fresh_trace = execute_fresh(sample, target_schema)
                final_success = not fresh_trace.failures
                token_cost += estimate_tokens(sample.content) + 120 + estimate_trace_cost(fresh_trace, skill=False)
                step_count = len(skill_trace.steps) + len(fresh_trace.steps)
                human_corrections = 0 if final_success else 1
        else:
            fresh_trace = execute_fresh(sample, target_schema)
            final_success = not fresh_trace.failures
            failure_reason = None if final_success else ";".join(fresh_trace.failures)
            token_cost += estimate_tokens(sample.content) + 120 + estimate_trace_cost(fresh_trace, skill=False)
            step_count = len(fresh_trace.steps)
            human_corrections = 0 if final_success else 1

        if mode == "auto_skill" and final_success:
            source_trace = execute_fresh(sample, target_schema)
            skill = merge_or_save(store, distill_skill(sample, target_schema, source_trace))
            generated_skill = True
            token_cost += 120
            new_skill_summary = f"{skill.skill_id}: markers={','.join(skill.required_markers)}"

        log = TaskLog(
            task_id=sample.task_id,
            sample_group=sample.group,
            task_type=sample.task_type,
            target_schema=sample.schema_path,
            matched_existing_skill=matched_skill is not None,
            matched_skill_id=matched_skill.skill_id if matched_skill else None,
            direct_success=direct_success,
            failure_reason=failure_reason,
            fell_back_to_fresh_execution=fell_back,
            final_success=final_success,
            token_cost=token_cost,
            step_count=step_count,
            human_corrections=human_corrections,
            generated_new_skill=generated_skill,
            new_skill_summary=new_skill_summary,
        )
        logs.append(log)
        append_jsonl(log_path, log.to_dict())

    mark_called_again(log_path)
    return logs


def load_manual_skills(store: SkillStore, manual_skill_path: Path) -> None:
    from .models import Skill

    data = read_json(manual_skill_path)
    for item in data.get("skills", []):
        store.save(Skill.from_dict(item))


def mark_called_again(log_path: Path) -> None:
    from .io import read_jsonl
    import json

    rows = read_jsonl(log_path)
    used = {row["matched_skill_id"] for row in rows if row.get("matched_skill_id")}
    for row in rows:
        summary = row.get("new_skill_summary") or ""
        skill_id = summary.split(":", 1)[0] if ":" in summary else None
        row["called_again_later"] = bool(skill_id and skill_id in used)
    log_path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def estimate_trace_cost(trace, skill: bool) -> int:
    base = 80 if skill else 180
    return base + len(trace.steps) * 25 + len(trace.failures) * 40

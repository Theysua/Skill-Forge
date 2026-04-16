from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from .io import read_jsonl, write_json


def summarize_logs(log_paths: list[Path], output_path: Path | None = None) -> dict[str, Any]:
    report: dict[str, Any] = {}
    for path in log_paths:
        mode = path.stem.replace("run_", "")
        rows = read_jsonl(path)
        report[mode] = summarize_mode(rows)
    if output_path:
        write_json(output_path, report)
    return report


def summarize_mode(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_group[row["sample_group"]].append(row)

    later_rows = [row for row in rows if row["sample_group"] in {"B", "C"}]
    hits = [row for row in later_rows if row["matched_existing_skill"]]
    hit_successes = [row for row in hits if row["direct_success"]]
    first_ten = rows[:10]
    last_twenty = rows[10:]

    return {
        "overall": {
            "task_count": len(rows),
            "final_success_rate": ratio(count(rows, "final_success"), len(rows)),
            "skill_distillation_rate": ratio(count(rows, "generated_new_skill"), count(rows, "final_success")),
            "reuse_hit_rate_BC": ratio(len(hits), len(later_rows)),
            "reuse_success_rate": ratio(len(hit_successes), len(hits)),
            "cost_reduction": cost_reduction(first_ten, last_twenty),
        },
        "groups": {group: summarize_group(items) for group, items in sorted(by_group.items())},
        "pass_status": pass_status(rows),
    }


def summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    hits = [row for row in rows if row["matched_existing_skill"]]
    return {
        "task_count": len(rows),
        "hit_rate": ratio(len(hits), len(rows)),
        "direct_success_rate": ratio(count(rows, "direct_success"), len(rows)),
        "final_success_rate": ratio(count(rows, "final_success"), len(rows)),
        "avg_token_cost": avg(rows, "token_cost"),
        "avg_step_count": avg(rows, "step_count"),
        "avg_human_corrections": avg(rows, "human_corrections"),
    }


def pass_status(rows: list[dict[str, Any]]) -> dict[str, Any]:
    later_rows = [row for row in rows if row["sample_group"] in {"B", "C"}]
    hits = [row for row in later_rows if row["matched_existing_skill"]]
    hit_successes = [row for row in hits if row["direct_success"]]
    reduction = cost_reduction(rows[:10], rows[10:])
    reduced_dimensions = sum(1 for value in reduction.values() if value >= 0.2)
    return {
        "reuse_hit_rate_BC_pass": ratio(len(hits), len(later_rows)) >= 0.3,
        "reuse_success_rate_pass": ratio(len(hit_successes), len(hits)) >= 0.6,
        "cost_reduction_pass": reduced_dimensions >= 2,
    }


def cost_reduction(first_rows: list[dict[str, Any]], later_rows: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "token_cost": reduction(avg(first_rows, "token_cost"), avg(later_rows, "token_cost")),
        "step_count": reduction(avg(first_rows, "step_count"), avg(later_rows, "step_count")),
        "human_corrections": reduction(avg(first_rows, "human_corrections"), avg(later_rows, "human_corrections")),
    }


def count(rows: list[dict[str, Any]], field: str) -> int:
    return sum(1 for row in rows if row.get(field))


def avg(rows: list[dict[str, Any]], field: str) -> float:
    if not rows:
        return 0.0
    return round(mean(float(row.get(field, 0)) for row in rows), 4)


def ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


def reduction(before: float, after: float) -> float:
    if before <= 0:
        return 0.0
    return round((before - after) / before, 4)

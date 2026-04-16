from __future__ import annotations

import argparse
from pathlib import Path

from .demo import seed_demo
from .metrics import summarize_logs
from .models import repo_path
from .runner import VALID_MODES, run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(prog="skillforge")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed-demo")

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--mode", choices=sorted(VALID_MODES), required=True)
    run_parser.add_argument("--samples-dir", default="data/samples")
    run_parser.add_argument("--reset-skills", action="store_true", default=True)
    run_parser.add_argument("--keep-skills", dest="reset_skills", action="store_false")

    summarize_parser = subparsers.add_parser("summarize")
    summarize_parser.add_argument("--logs-dir", default="generated/logs")

    args = parser.parse_args()
    root = repo_path()

    if args.command == "seed-demo":
        seed_demo(root)
        print("Seeded demo schemas, samples, and manual skills.")
        return

    if args.command == "run":
        mode = args.mode
        log_path = root / f"generated/logs/run_{mode}.jsonl"
        if log_path.exists():
            log_path.unlink()
        skill_dir = root / f"generated/skills/{mode}"
        logs = run_experiment(
            mode=mode,
            samples_dir=root / args.samples_dir,
            skill_dir=skill_dir,
            log_path=log_path,
            manual_skill_path=root / "configs/manual_skills.json",
            reset_skills=args.reset_skills,
        )
        print(f"Ran {len(logs)} tasks in {mode} mode. Log: {log_path}")
        return

    if args.command == "summarize":
        logs_dir = root / args.logs_dir
        log_paths = sorted(logs_dir.glob("run_*.jsonl"))
        report = summarize_logs(log_paths, root / "generated/logs/summary.json")
        for mode, mode_report in report.items():
            overall = mode_report["overall"]
            print(
                f"{mode}: hit_BC={overall['reuse_hit_rate_BC']}, "
                f"reuse_success={overall['reuse_success_rate']}, "
                f"distill={overall['skill_distillation_rate']}, "
                f"cost_reduction={overall['cost_reduction']}"
            )


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--femstac-pdf-dir", required=True)
    parser.add_argument("--invoice2data-compare-dir", required=True)
    parser.add_argument("--repo-root", default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()

    root = Path(args.repo_root)
    samples_dir = root / "data/samples"
    schemas_dir = root / "data/schemas"
    samples_dir.mkdir(parents=True, exist_ok=True)
    schemas_dir.mkdir(parents=True, exist_ok=True)

    for path in samples_dir.glob("[ABC]-*.json"):
        path.unlink()

    write_json(
        schemas_dir / "invoice_public.json",
        {
            "name": "invoice_public",
            "fields": ["invoice_number", "vendor", "total", "date"],
            "required": ["invoice_number", "total", "date"],
        },
    )

    samples: list[dict[str, Any]] = []
    femstac_paths = []
    for path in sorted(Path(args.femstac_pdf_dir).glob("*.pdf")):
        text = pdf_text(path)
        if "Bill To:" in text and re.search(r"INVOICE\s*\n#\s*\d+", text, re.I):
            femstac_paths.append(path)
        if len(femstac_paths) == 20:
            break
    if len(femstac_paths) < 20:
        raise ValueError(f"Need 20 usable femstac PDFs, found {len(femstac_paths)}")
    for offset, path in enumerate(femstac_paths):
        group = "A" if offset < 10 else "B"
        index = offset + 1 if group == "A" else offset - 9
        samples.append(build_femstac_sample(path, group, index))

    invoice2data_paths = find_invoice2data_paths(Path(args.invoice2data_compare_dir))[:10]
    for index, path in enumerate(invoice2data_paths, start=1):
        samples.append(build_invoice2data_sample(path, index))

    for sample in samples:
        write_json(samples_dir / f"{sample['task_id']}.json", sample)

    write_json(
        root / "data/source_manifest.json",
        {
            "sources": [
                {
                    "name": "femstac/Sample-Pdf-invoices",
                    "url": "https://github.com/femstac/Sample-Pdf-invoices",
                    "used_for": "A and B groups",
                    "note": "Repository README says the PDFs are synthetic and based on Tableau Global Superstore data.",
                    "sample_count": 20,
                },
                {
                    "name": "invoice-x/invoice2data",
                    "url": "https://github.com/invoice-x/invoice2data",
                    "used_for": "C group",
                    "license": "MIT",
                    "sample_count": 10,
                },
            ],
            "total_samples": len(samples),
        },
    )
    print(f"Wrote {len(samples)} samples to {samples_dir}")


def build_femstac_sample(path: Path, group: str, index: int) -> dict[str, Any]:
    text = pdf_text(path)
    match = re.match(r"invoice_(?P<name>.+)_(?P<number>\d+)\.pdf", path.name)
    if not match:
        raise ValueError(f"Unexpected femstac filename: {path.name}")
    vendor = match.group("name").replace("_", " ")
    expected = {
        "invoice_number": match.group("number"),
        "vendor": vendor,
        "total": extract_money_after(text, "Balance Due") or extract_money_after(text, "Total"),
        "date": normalize_date(extract_value_after(text, "Date")),
    }
    return {
        "task_id": f"{group}-{index:03d}",
        "group": group,
        "task_type": "invoice_extraction",
        "description": "Extract invoice fields from a PDF text layer.",
        "schema_path": "data/schemas/invoice_public.json",
        "content": text,
        "expected": {key: value for key, value in expected.items() if value},
        "source": {
            "name": "femstac/Sample-Pdf-invoices",
            "file": path.name,
        },
    }


def build_invoice2data_sample(path: Path, index: int) -> dict[str, Any]:
    text = pdf_text(path)
    expected_data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))[0]
    expected = {
        "invoice_number": str(expected_data.get("invoice_number", "")).lstrip("# "),
        "total": normalize_amount(expected_data.get("amount")),
        "date": str(expected_data.get("date", "")),
    }
    return {
        "task_id": f"C-{index:03d}",
        "group": "C",
        "task_type": "invoice_extraction",
        "description": "Extract invoice fields from a different public invoice fixture set.",
        "schema_path": "data/schemas/invoice_public.json",
        "content": text,
        "expected": {key: value for key, value in expected.items() if value},
        "source": {
            "name": "invoice-x/invoice2data",
            "file": path.name,
        },
    }


def find_invoice2data_paths(compare_dir: Path) -> list[Path]:
    paths = []
    for path in sorted(compare_dir.glob("*.pdf")):
        if path.with_suffix(".json").exists():
            paths.append(path)
    return paths


def pdf_text(path: Path) -> str:
    result = subprocess.run(["pdftotext", str(path), "-"], check=True, text=True, capture_output=True)
    return result.stdout.strip()


def extract_value_after(text: str, label: str) -> str | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        if line.lower().rstrip(":") == label.lower():
            for value in lines[index + 1 : index + 5]:
                if value:
                    return value
    return None


def extract_money_after(text: str, label: str) -> str | None:
    value = extract_value_after(text, label)
    if value:
        return normalize_amount(value)
    pattern = re.compile(rf"{re.escape(label)}\s*:?\s*\$?(?P<value>[0-9,]+\.\d{{2}})", re.I)
    match = pattern.search(text)
    if match:
        return normalize_amount(match.group("value"))
    return None


def normalize_amount(value: object) -> str:
    if value is None:
        return ""
    return str(value).replace("$", "").replace(",", "").strip()


def normalize_date(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.replace(",", " ").split())
    for date_format in ("%Y-%m-%d", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(cleaned, date_format).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return value


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

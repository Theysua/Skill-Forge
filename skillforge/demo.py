from __future__ import annotations

from pathlib import Path

from .io import write_json


def seed_demo(root: Path) -> None:
    write_json(
        root / "data/schemas/invoice.json",
        {
            "name": "invoice",
            "fields": ["invoice_number", "vendor", "total", "date"],
            "required": ["invoice_number", "vendor", "total", "date"],
        },
    )
    write_json(
        root / "data/schemas/order.json",
        {
            "name": "order",
            "fields": ["order_number", "vendor", "total", "date"],
            "required": ["order_number", "vendor", "total", "date"],
        },
    )

    samples = build_samples()
    for sample in samples:
        write_json(root / f"data/samples/{sample['task_id']}.json", sample)

    write_json(
        root / "configs/manual_skills.json",
        {
            "skills": [
                {
                    "skill_id": "manual_invoice_extractor",
                    "name": "Manual invoice extractor",
                    "task_type": "invoice_extraction",
                    "applicable_groups": ["A", "B"],
                    "required_markers": ["invoice", "vendor", "total"],
                    "input_requirements": ["Plain text invoice-like input"],
                    "output_schema": {
                        "name": "invoice",
                        "fields": ["invoice_number", "vendor", "total", "date"],
                        "required": ["invoice_number", "vendor", "total", "date"],
                    },
                    "key_steps": ["Find invoice markers", "Extract labeled fields", "Validate required fields"],
                    "failure_guards": ["Fall back when invoice markers are absent"],
                    "confidence": 0.8,
                    "source_task_ids": ["manual"],
                    "reuse_count": 0,
                    "success_count": 0,
                }
            ]
        },
    )


def build_samples() -> list[dict]:
    rows = []
    for index in range(1, 11):
        rows.append(invoice_sample("A", index, "invoice", "Vendor", "Total", f"Acme Supplier {index}"))
    for index in range(1, 11):
        label = "Supplier" if index % 2 else "Vendor"
        total_label = "Amount Due" if index % 2 else "Grand Total"
        rows.append(invoice_sample("B", index, "Invoice", label, total_label, f"Northwind Parts {index}"))
    for index in range(1, 6):
        rows.append(order_sample("C", index, f"Web Store {index}"))
    for index in range(6, 11):
        rows.append(invoice_sample("C", index, "Receipt", "Merchant", "Paid", f"Field Shop {index}"))
    return rows


def invoice_sample(group: str, index: int, doc_label: str, vendor_label: str, total_label: str, vendor: str) -> dict:
    task_id = f"{group}-{index:03d}"
    invoice_number = f"INV-{group}{index:04d}"
    total = f"{100 + index}.50"
    date = f"2026-04-{index:02d}"
    content = f"{doc_label} No: {invoice_number}\n{vendor_label}: {vendor}\n{total_label}: ${total}\nDate: {date}"
    return {
        "task_id": task_id,
        "group": group,
        "task_type": "invoice_extraction",
        "description": "Extract invoice fields into JSON.",
        "schema_path": "data/schemas/invoice.json",
        "content": content,
        "expected": {
            "invoice_number": invoice_number,
            "vendor": vendor,
            "total": total,
            "date": date,
        },
    }


def order_sample(group: str, index: int, vendor: str) -> dict:
    task_id = f"{group}-{index:03d}"
    order_number = f"ORD-C{index:04d}"
    total = f"{220 + index}.00"
    date = f"2026-04-{10 + index:02d}"
    content = f"Order Confirmation: {order_number}\nFrom: {vendor}\nTotal: ${total}\nDate: {date}"
    return {
        "task_id": task_id,
        "group": group,
        "task_type": "invoice_extraction",
        "description": "Extract invoice-like commercial fields into JSON.",
        "schema_path": "data/schemas/invoice.json",
        "content": content,
        "expected": {
            "invoice_number": order_number,
            "vendor": vendor,
            "total": total,
            "date": date,
        },
    }

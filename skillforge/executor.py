from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from .models import ExecutionTrace, Sample, Skill


FIELD_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "invoice_number": [
        re.compile(r"INVOICE\s*#\s*(?P<value>[A-Z0-9-]+)", re.I),
        re.compile(r"Invoice\s+(?P<value>INV/[A-Z0-9/.-]+)", re.I),
        re.compile(r"(?:invoice number|invoice no)[ \t\r\n:#.-]*(?P<value>[A-Z0-9][A-Z0-9_/.-]+)", re.I),
        re.compile(r"(?:factuurnummer|facture n[°o]|rechnungsnr\.?)[ \t\r\n:#.-]*(?P<value>[A-Z0-9][A-Z0-9_/.-]+)", re.I),
        re.compile(r"(?:inv|receipt)[ \t#:.-]+(?:no)?[ \t#:.-]*(?P<value>[A-Z0-9][A-Z0-9/.-]+)", re.I),
        re.compile(r"(?:order confirmation|order number|order no|order id|booking id|confirmation)[ \t#:.-]+(?P<value>[A-Z0-9-]+)", re.I),
        re.compile(r"(?P<value>INV-[A-Z0-9-]+)", re.I),
    ],
    "vendor": [
        re.compile(r"(?:vendor|supplier|from|merchant)[ \t:.-]*(?P<value>[A-Za-z0-9 &.,'-]+)", re.I),
    ],
    "total": [
        re.compile(r"(?:balance due|total amount due|amount due|grand total|paid|total)[ \t\r\n:.-]*[$]?(?P<value>[0-9,]+(?:\.[0-9]{2})?)", re.I),
    ],
    "date": [
        re.compile(r"(?:invoice date|date|issued)[ \t\r\n:.-]*(?P<value>[A-Za-z]{3,9}\s+\d{1,2}\s*,?\s+\d{4})", re.I),
        re.compile(r"(?:date|issued|invoice date)[ \t:.-]*(?P<value>\d{4}-\d{2}-\d{2})", re.I),
        re.compile(r"(?:date|issued|invoice date)[ \t\r\n:.-]*(?P<value>\d{1,2}/\d{1,2}/\d{4})", re.I),
        re.compile(r"(?:date|issued|invoice date)[ \t\r\n:.-]*(?P<value>\d{1,2}-\d{1,2}-\d{4})", re.I),
        re.compile(r"(?:factuurdatum)[ \t\r\n:.-]*(?P<value>\d{1,2}\s+[A-Za-z]+\s+\d{4})", re.I),
        re.compile(r"(?:facture n[°o]\s*[A-Z0-9]+ du)[ \t\r\n:.-]*(?P<value>\d{1,2}\s+[A-Za-z]+\s+\d{4})", re.I),
        re.compile(r"(?P<value>\d{4}-\d{2}-\d{2})"),
    ],
    "order_number": [
        re.compile(r"(?:order|order no|confirmation)[ \t#:.-]*(?P<value>[A-Z0-9-]+)", re.I),
    ],
    "tracking_number": [
        re.compile(r"(?:tracking|tracking no|waybill)[ \t#:.-]*(?P<value>[A-Z0-9-]+)", re.I),
    ],
}


def execute_fresh(sample: Sample, target_schema: dict[str, Any]) -> ExecutionTrace:
    steps = [
        "Read unstructured content.",
        "Load target schema fields.",
        "Extract candidate field values with parser patterns.",
        "Validate extracted output against expected fields when available.",
    ]
    output = extract_fields(sample.content, target_schema)
    failures = missing_fields(output, sample.expected)
    return ExecutionTrace(
        input_summary=summarize_content(sample.content),
        steps=steps,
        tools=["regex_parser", "schema_validator"],
        failures=failures,
        final_path="fresh_execution: regex extraction followed by schema validation",
        output=output,
    )


def execute_with_skill(sample: Sample, skill: Skill) -> ExecutionTrace:
    steps = [
        f"Load and check skill {skill.skill_id}.",
        "Apply skill extraction steps.",
        "Validate extracted output.",
    ]
    output = extract_fields(sample.content, skill.output_schema)
    failures = missing_fields(output, sample.expected)
    if not has_required_markers(sample.content, skill.required_markers):
        failures.append("required_markers_not_found")
    return ExecutionTrace(
        input_summary=summarize_content(sample.content),
        steps=steps,
        tools=["skill_router", "regex_parser", "schema_validator"],
        failures=failures,
        final_path=f"skill_execution:{skill.skill_id}",
        output=output,
    )


def extract_fields(content: str, target_schema: dict[str, Any]) -> dict[str, Any]:
    fields = target_schema.get("fields", [])
    output: dict[str, Any] = {}
    for field in fields:
        value = extract_one(content, str(field))
        if value is not None:
            output[str(field)] = normalize_value(str(field), value)
    return output


def extract_one(content: str, field: str) -> str | None:
    fallback = extract_from_lines(content, field)
    if fallback is not None:
        return fallback
    inline = extract_inline_label(content, field)
    if inline is not None:
        return inline
    for pattern in FIELD_PATTERNS.get(field, []):
        match = pattern.search(content)
        if match:
            return clean_value(match.group("value"))
    return None


def extract_from_lines(content: str, field: str) -> str | None:
    lines = [line.strip() for line in content.splitlines()]
    nonempty = [line for line in lines if line]
    paired_invoice = extract_paired_invoice_labels(nonempty)
    if field in paired_invoice:
        return paired_invoice[field]
    if field == "vendor":
        for index, line in enumerate(nonempty):
            if line.lower().rstrip(":") in {"bill to", "customer", "client"}:
                return next_value(nonempty, index)
    if field == "invoice_number":
        for index, line in enumerate(nonempty):
            if line.lower() == "invoice" and index + 1 < len(nonempty) and nonempty[index + 1].startswith("#"):
                return clean_value(nonempty[index + 1].lstrip("#"))
            if line.lower().rstrip(":").strip() in {"invoice number", "invoice no", "invoice #", "booking id"}:
                value = next_value(nonempty, index)
                if value:
                    return value
    if field == "date":
        for index, line in enumerate(nonempty):
            label = line.lower().rstrip(":").strip()
            if label in {"date", "invoice date", "rechnungsdatum", "factuurdatum"}:
                value = next_value(nonempty, index)
                if value:
                    return value
    if field == "total":
        candidates = []
        saw_total_label = False
        for index, line in enumerate(nonempty):
            label = line.lower().rstrip(":").strip()
            if label in {
                "balance due",
                "total",
                "totaal",
                "grand total",
                "amount",
                "amount due",
                "total amount due",
                "total ttc",
                "somme à payer",
                "montant du prélèvement",
                "total eur",
            } or label.startswith("total amount due"):
                saw_total_label = True
                value = next_money_value(nonempty, index)
                if value:
                    candidates.append(value)
        if candidates:
            return candidates[-1]
        if saw_total_label:
            return last_money_value(nonempty)
    return None


def extract_paired_invoice_labels(lines: list[str]) -> dict[str, str]:
    for index, line in enumerate(lines):
        if line.lower().rstrip(":") == "invoice number" and index + 3 < len(lines):
            if lines[index + 1].lower().rstrip(":") == "invoice date":
                return {
                    "invoice_number": clean_value(lines[index + 2]),
                    "date": clean_value(lines[index + 3]),
                }
        if line.lower().rstrip(":") == "rechnungsnr." and index + 4 < len(lines):
            if lines[index + 1].lower().rstrip(":") == "rechnungsdatum":
                for number_index in range(index + 2, min(index + 8, len(lines))):
                    if re.fullmatch(r"\d{5,}", lines[number_index]):
                        date = next(
                            (
                                candidate
                                for candidate in lines[number_index + 1 : number_index + 5]
                                if re.search(r"\d{1,2}\.\s+[A-Za-z]+\s+\d{4}", candidate)
                            ),
                            "",
                        )
                        return {"invoice_number": clean_value(lines[number_index]), "date": clean_value(date)}
    return {}


def extract_inline_label(content: str, field: str) -> str | None:
    if field == "date":
        patterns = [
            re.compile(r"Invoice Date:\s*(?P<value>\d{1,2}[-/]\d{1,2}[-/]\d{4})", re.I),
            re.compile(r"Factuurdatum:\s*(?P<value>\d{1,2}\s+[A-Za-z]+\s+\d{4})", re.I),
            re.compile(r"Date\s*:\s*(?P<value>\d{1,2}/\d{1,2}/\d{4})", re.I),
        ]
    elif field == "invoice_number":
        patterns = [
            re.compile(r"Booking ID\s*(?P<value>[A-Z0-9-]+)", re.I),
            re.compile(r"Factuurnummer:\s*(?P<value>[A-Z0-9-]+)", re.I),
            re.compile(r"Facture n[°o]\s*(?P<value>[A-Z0-9-]+)", re.I),
        ]
    else:
        return None
    for pattern in patterns:
        match = pattern.search(content)
        if match:
            return clean_value(match.group("value"))
    return None


def next_value(lines: list[str], index: int) -> str | None:
    for value in lines[index + 1 : index + 5]:
        cleaned = clean_value(value)
        if cleaned and cleaned.lower().rstrip(":") not in {
            "ship to",
            "bill to",
            "invoice date",
            "invoice number",
            "rechnungsdatum",
            "pos",
            "menge",
        }:
            return cleaned
    return None


def next_money_value(lines: list[str], index: int) -> str | None:
    for value in lines[index + 1 : index + 7]:
        currency_money = re.search(r"(?:\$|€|Rs)\s*(?P<value>[0-9][0-9.,]*)|(?P<after>[0-9][0-9.,]*)\s*(?:€|Rs)", value)
        if currency_money:
            return currency_money.group("value") or currency_money.group("after")
        plain_money = re.fullmatch(
            r"(?P<plain>[0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+[.,][0-9]{2})",
            value,
        )
        if plain_money:
            return plain_money.group("plain")
    return None


def last_money_value(lines: list[str]) -> str | None:
    for value in reversed(lines):
        money = re.fullmatch(r"(?:\$|€|Rs)?\s*(?P<value>[0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+[.,][0-9]{2})", value)
        if money:
            return money.group("value")
    return None


def clean_value(value: str) -> str:
    return value.strip().strip(" .,:;")


def normalize_value(field: str, value: str) -> str:
    if field == "total":
        return normalize_amount(value)
    if field == "date":
        return normalize_date(value)
    if field == "invoice_number":
        return value.lstrip("# ")
    return value


def normalize_amount(value: str) -> str:
    cleaned = value.replace("$", "").replace("€", "").replace("Rs", "").strip()
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    return cleaned


def normalize_date(value: str) -> str:
    cleaned = " ".join(value.replace(",", " ").split())
    cleaned = translate_months(cleaned)
    for date_format in ("%Y-%m-%d", "%b %d %Y", "%B %d %Y", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y"):
        try:
            return datetime.strptime(cleaned, date_format).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return value


def translate_months(value: str) -> str:
    month_map = {
        "janvier": "January",
        "février": "February",
        "fevrier": "February",
        "mars": "March",
        "avril": "April",
        "mai": "May",
        "juin": "June",
        "juillet": "July",
        "août": "August",
        "aout": "August",
        "septembre": "September",
        "octobre": "October",
        "novembre": "November",
        "décembre": "December",
        "decembre": "December",
        "januari": "January",
        "februari": "February",
        "maart": "March",
        "april": "April",
        "mei": "May",
        "juni": "June",
        "juli": "July",
        "augustus": "August",
        "september": "September",
        "oktober": "October",
        "november": "November",
        "december": "December",
    }
    translated = value
    for source, target in month_map.items():
        translated = re.sub(source, target, translated, flags=re.I)
    translated = re.sub(r"(\d{1,2})\.\s+([A-Za-z]+)\s+(\d{4})", r"\1 \2 \3", translated)
    return translated


def missing_fields(output: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    failures = []
    for key, expected_value in expected.items():
        if key not in output:
            failures.append(f"missing:{key}")
        elif not values_match(key, output[key], expected_value):
            failures.append(f"mismatch:{key}")
    return failures


def values_match(key: str, actual: Any, expected: Any) -> bool:
    if key == "total":
        try:
            return abs(float(str(actual)) - float(str(expected))) < 0.001
        except ValueError:
            pass
    return str(actual).lower() == str(expected).lower()


def has_required_markers(content: str, markers: list[str]) -> bool:
    lowered = content.lower()
    if not markers:
        return True
    return any(marker.lower() in lowered for marker in markers)


def summarize_content(content: str, limit: int = 160) -> str:
    compact = " ".join(content.split())
    return compact[:limit]

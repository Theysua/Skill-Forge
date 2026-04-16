# Skill Forge

Skill Forge is a minimal experiment harness for testing one hypothesis:

> Successful execution traces can be automatically distilled into reusable skills, and those skills reduce the cost of later tasks in the same domain.

The first task domain is:

**Unstructured content -> structured output**

Examples:

- Web page text -> JSON
- Email text -> fields
- PDF/OCR text -> a standard schema

## Experiment Design

The experiment has three sample groups:

- `A`: 10 training samples. Skills should start to emerge here.
- `B`: 10 near-neighbor samples. Skills should be reused here.
- `C`: 10 far-neighbor samples. Skills should show limited transfer here.

The three system modes are:

- `memory`: only retrieves previous successful traces.
- `manual_skill`: uses manually written skills from `configs/manual_skills.json`.
- `auto_skill`: automatically distills a new skill after successful execution.

## Repository Layout

```text
skillforge/             Experiment engine
configs/                Experiment config and manual skills
data/samples/           Put the 30 sample JSON files here
data/schemas/           Target output schemas
generated/skills/       Auto-generated skills
generated/logs/         JSONL run logs and summary reports
tests/                  Unit tests for the experiment harness
```

## Sample Format

Each sample is a JSON file:

```json
{
  "task_id": "A-001",
  "group": "A",
  "task_type": "invoice_extraction",
  "description": "Extract invoice fields into JSON.",
  "schema_path": "data/schemas/invoice.json",
  "content": "Invoice No: INV-1001\nVendor: Acme Tools\nTotal: $120.50\nDate: 2026-04-01",
  "expected": {
    "invoice_number": "INV-1001",
    "vendor": "Acme Tools",
    "total": "120.50",
    "date": "2026-04-01"
  }
}
```

## Quick Start

Create demo samples:

```bash
python3 -m skillforge.cli seed-demo
```

Or build the public sample corpus used for the current experiment:

```bash
git clone --depth 1 https://github.com/invoice-x/invoice2data.git /tmp/skillforge_sources/invoice2data
git clone --depth 1 https://github.com/femstac/Sample-Pdf-invoices.git /tmp/skillforge_sources/Sample-Pdf-invoices
mkdir -p /tmp/skillforge_sources/femstac_30/pdfs
unzip -Z1 "/tmp/skillforge_sources/Sample-Pdf-invoices/1000+ PDF_Invoice_Folder.zip" | grep -i "\\.pdf$" | head -30 > /tmp/skillforge_sources/femstac_30/list.txt
while IFS= read -r f; do unzip -qq -j "/tmp/skillforge_sources/Sample-Pdf-invoices/1000+ PDF_Invoice_Folder.zip" "$f" -d /tmp/skillforge_sources/femstac_30/pdfs; done < /tmp/skillforge_sources/femstac_30/list.txt
python3 scripts/build_public_samples.py --femstac-pdf-dir /tmp/skillforge_sources/femstac_30/pdfs --invoice2data-compare-dir /tmp/skillforge_sources/invoice2data/tests/compare
```

Run the three modes:

```bash
python3 -m skillforge.cli run --mode memory
python3 -m skillforge.cli run --mode manual_skill
python3 -m skillforge.cli run --mode auto_skill
```

Summarize results:

```bash
python3 -m skillforge.cli summarize
```

Run tests:

```bash
python3 -m unittest discover -s tests
```

## Pass Criteria

The minimum pass line for the `auto_skill` mode is:

- Reuse hit rate across `B + C` >= 30%
- Direct success rate after skill hit >= 60%
- Cost reduction from first 10 samples to last 20 samples >= 20% on at least two of:
  - token estimate
  - step count
  - human correction count

This repo does not claim product completeness. It is only the floor test: can real execution history produce future reusable capability units?

## Current Corpus

The checked-in sample set contains 30 PDF-derived text samples:

- `A/B`: 20 synthetic SuperStore PDF invoices from `femstac/Sample-Pdf-invoices`.
- `C`: 10 public invoice fixtures from `invoice-x/invoice2data`.

See `data/source_manifest.json` for source notes.

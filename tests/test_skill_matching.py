import unittest

from skillforge.models import Sample, Skill
from skillforge.skills import match_skill


class SkillMatchingTest(unittest.TestCase):
    def test_matches_by_task_type_and_markers(self):
        sample = Sample(
            task_id="A-001",
            group="A",
            task_type="invoice_extraction",
            description="Extract invoice fields",
            schema_path="data/schemas/invoice.json",
            content="Invoice No: INV-1\nVendor: Acme\nTotal: $10.00",
            expected={},
        )
        skill = Skill(
            skill_id="skill_1",
            name="Invoice extractor",
            task_type="invoice_extraction",
            applicable_groups=["A"],
            required_markers=["invoice", "vendor", "total"],
            input_requirements=[],
            output_schema={"fields": ["invoice_number"]},
            key_steps=[],
            failure_guards=[],
            confidence=0.5,
        )
        self.assertEqual(match_skill(sample, [skill]), skill)


if __name__ == "__main__":
    unittest.main()

"""Controlled workbook import checks. Simulated grades are never research results."""
import tempfile
import unittest
from pathlib import Path

try:
    import openpyxl
except ModuleNotFoundError:
    openpyxl = None
else:
    from numerical_workbook_import import import_reviews

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "docs/implementation/evaluation_revalidation/outputs/review/blinded_grading.xlsx"


@unittest.skipIf(openpyxl is None, "Run workbook tests with the bundled Python runtime")
class WorkbookImportTest(unittest.TestCase):
    def setUp(self):
        if not TEMPLATE.exists():
            self.skipTest("Generate the blinded workbook first")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.paths = [Path(self.temporary.name) / name for name in ("a.xlsx", "b.xlsx", "c.xlsx")]
        for path, reviewer in zip(self.paths, ("reviewer-a", "reviewer-b", "adjudicator")):
            book = openpyxl.load_workbook(TEMPLATE)
            sheet = book["Review"]
            for row in range(2, 42):
                if sheet.cell(row, 2).value != "calibration":
                    continue
                for col, value in {8: reviewer, 9: "CHANGES_REQUESTED", 10: 10, 11: "LOCKED",
                                   12: "0", 15: "No supporting evidence", 16: "Requirement is missing",
                                   17: "0", 20: "No supporting evidence", 21: "Requirement is missing",
                                   23: "Controlled adjudication fixture"}.items():
                    sheet.cell(row, col).value = value
            book.save(path)

    def test_import_keeps_frozen_cases_and_distinct_reviewers(self):
        result = import_reviews(*self.paths, "calibration")
        self.assertEqual(len(result["cases"]), 40)
        self.assertEqual(result["review_audit"]["reviewer_a"], "reviewer-a")
        graded = [case for case in result["cases"] if case["partition"] == "calibration"]
        self.assertTrue(all(case["human_judgment"]["rubric_score"] == 0 for case in graded))
        self.assertTrue(all(case["human_judgment"]["outcome"] is None for case in result["cases"] if case["partition"] != "calibration"))

    def test_refuses_reused_reviewer_and_changed_case(self):
        with self.assertRaisesRegex(ValueError, "independent reviewers"):
            import_reviews(self.paths[0], self.paths[0], self.paths[2], "calibration")
        book = openpyxl.load_workbook(self.paths[1])
        book["Cases"]["J2"] = "changed evidence"
        book.save(self.paths[1])
        with self.assertRaisesRegex(ValueError, "Frozen case"):
            import_reviews(*self.paths, "calibration")

    def test_refuses_fabricated_evidence_and_retains_insufficient_exclusion(self):
        book = openpyxl.load_workbook(self.paths[0])
        sheet = book["Review"]
        sheet["L2"] = "25"
        sheet["M2"] = "missing.py"
        sheet["N2"] = "invented evidence"
        book.save(self.paths[0])
        with self.assertRaisesRegex(ValueError, "verbatim evidence"):
            import_reviews(*self.paths, "calibration")
        for path in self.paths:
            workbook = openpyxl.load_workbook(path)
            review = workbook["Review"]
            review["I2"] = "INSUFFICIENT_EVIDENCE"
            review["J2"] = None
            review["L2"] = "INSUFFICIENT"
            review["M2"] = None
            review["N2"] = None
            workbook.save(path)
        imported = import_reviews(*self.paths, "calibration")
        case = next(case for case in imported["cases"] if case["case_id"] == sheet["A2"].value)
        self.assertEqual(case["human_judgment"]["exclusion_reason"], "insufficient_evidence")
        self.assertIsNone(case["human_judgment"]["rubric_score"])


if __name__ == "__main__":
    unittest.main()

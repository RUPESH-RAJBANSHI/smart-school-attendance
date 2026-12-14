import unittest

from modules.reports import build_excel_report, build_pdf_report
from modules.reports import _spreadsheet_safe_rows


class ReportExportTests(unittest.TestCase):
    def test_builds_excel_and_pdf_downloads(self):
        rows = [
            {
                "Student ID": "S-100",
                "Name": "Test Student",
                "Class": "Class 1",
                "Date": "2026-12-14",
                "Time": "09:00:00 AM",
                "Status": "Present",
            }
        ]

        excel = build_excel_report(rows)
        pdf = build_pdf_report(rows, "Attendance report")

        self.assertTrue(excel.startswith(b"PK"))
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_spreadsheet_exports_neutralize_formula_values(self):
        rows = [
            {
                "Student ID": "S-100",
                "Name": "=1+1",
                "Class": "Class 1",
                "Date": "2026-12-14",
                "Time": "09:00:00 AM",
                "Status": "Present",
            }
        ]

        safe_rows = _spreadsheet_safe_rows(rows)

        self.assertEqual(safe_rows[0]["Name"], "'=1+1")


if __name__ == "__main__":
    unittest.main()

import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import invoice_check as ic

HEADER = "invoice_no,date,gstin,hsn,taxable,rate,cgst,sgst,igst,total\n"
GOOD = "INV-101,2026-12-01,27AABCU9603R1ZM,8471,10000.00,18,900.00,900.00,0,11800.00\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "invoices.csv")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, text):
        with io.open(self.path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = ic.main(list(args))
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 2
        return code, out.getvalue(), err.getvalue()

    def check(self, body):
        self.write(HEADER + body)
        return self.run_cli("check", self.path)


class TestClean(Case):
    def test_clean_invoice(self):
        code, out, err = self.check(GOOD)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, "1 invoice, 1 row clean\n")

    def test_blank_lines_skipped(self):
        code, out, _ = self.check(GOOD + "\n" + GOOD.replace("INV-101", "INV-102"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "2 invoices, 2 rows clean\n")

    def test_tolerance_of_one_rupee(self):
        _, out, _ = self.check("INV-101,2026-12-01,27AABCU9603R1ZM,8471,10000.00,18,900.00,900.00,0,11800.99\n")
        self.assertEqual(out, "1 invoice, 1 row clean\n")


class TestFindings(Case):
    def test_total_mismatch(self):
        _, out, _ = self.check("INV-102,2026-12-02,27AABCU9603R1ZM,8471,5000.00,18,450.00,450.00,0,5500.00\n")
        self.assertIn("line 2 INV-102: TOTAL: 5000.00 + 900.00 is 5900.00, the invoice says 5500.00", out)

    def test_hsn_length(self):
        _, out, _ = self.check("INV-103,2026-12-03,27AABCU9603R1ZM,847,2500.00,18,225.00,225.00,0,2950.00\n")
        self.assertIn("HSN: '847' is not 4, 6 or 8 digits", out)

    def test_mixed_tax(self):
        _, out, _ = self.check("INV-104,2026-12-04,27AABCU9603R1ZM,8471,4000.00,18,360.00,0,360.00,4720.00\n")
        self.assertIn("MIXED TAX: IGST and CGST or SGST on the same invoice", out)

    def test_gstin_shape(self):
        _, out, _ = self.check("INV-105,2026-12-05,27AABCU9603R1Z,8471,3000.00,18,270.00,270.00,0,3540.00\n")
        self.assertIn("GSTIN SHAPE", out)

    def test_gstin_state_code(self):
        _, out, _ = self.check("INV-106,2026-12-05,99AABCU9603R1ZM,8471,3000.00,18,270.00,270.00,0,3540.00\n")
        self.assertIn("GSTIN STATE: '99AABCU9603R1ZM' starts with state code 99", out)

    def test_bad_rate(self):
        _, out, _ = self.check("INV-107,2026-12-05,27AABCU9603R1ZM,8471,3000.00,17,255.00,255.00,0,3510.00\n")
        self.assertIn("RATE: 17.00% is not a GST slab", out)

    def test_tax_mismatch(self):
        _, out, _ = self.check("INV-108,2026-12-05,27AABCU9603R1ZM,8471,3000.00,18,200.00,200.00,0,3400.00\n")
        self.assertIn("TAX: 400.00 on 3000.00 at 18.00% should be about 540.00", out)

    def test_duplicate_number(self):
        _, out, _ = self.check(GOOD + GOOD)
        self.assertIn("line 3 INV-101: DUPLICATE: invoice number 'INV-101' already used on line 1", out)

    def test_two_findings_on_one_row(self):
        _, out, _ = self.check("INV-109,2026-12-05,27AABCU9603R1Z,8471,3000.00,17,255.00,255.00,0,3510.00\n")
        self.assertIn("GSTIN SHAPE", out)
        self.assertIn("RATE: 17.00%", out)

    def test_header_counts(self):
        _, out, _ = self.check(GOOD + "INV-102,2026-12-02,27AABCU9603R1ZM,847,1000.00,18,90.00,90.00,0,1180.00\n")
        self.assertEqual(out.splitlines()[0], "2 invoices, 1 row clean, 1 row with findings")


class TestErrors(Case):
    def test_missing_column(self):
        self.write("invoice_no,date,gstin,hsn,taxable,rate,cgst,sgst,igst\n")
        code, _, err = self.run_cli("check", self.path)
        self.assertEqual(code, 2)
        self.assertIn("is missing the column(s): total", err)

    def test_empty_value(self):
        _, _, err = self.check("INV-101,2026-12-01,27AABCU9603R1ZM,8471,,18,900.00,900.00,0,11800.00\n")[:3]
        self.assertIn("no value in the 'taxable' column", err)

    def test_bad_date(self):
        _, _, err = self.check("INV-101,01-12-2026,27AABCU9603R1ZM,8471,1000.00,18,90.00,90.00,0,1180.00\n")[:3]
        self.assertIn("is not YYYY-MM-DD", err)

    def test_impossible_date(self):
        _, _, err = self.check("INV-101,2026-02-30,27AABCU9603R1ZM,8471,1000.00,18,90.00,90.00,0,1180.00\n")[:3]
        self.assertIn("is not a real date", err)

    def test_bad_amount(self):
        _, _, err = self.check("INV-101,2026-12-01,27AABCU9603R1ZM,8471,1o00.00,18,90.00,90.00,0,1180.00\n")[:3]
        self.assertIn("is not an amount", err)

    def test_missing_file(self):
        code, _, err = self.run_cli("check", os.path.join(self.dir, "nope.csv"))
        self.assertEqual(code, 2)
        self.assertIn("no file", err)

    def test_no_rows(self):
        self.write(HEADER)
        code, _, err = self.run_cli("check", self.path)
        self.assertEqual(code, 2)
        self.assertIn("has no invoice rows", err)


if __name__ == "__main__":
    unittest.main()

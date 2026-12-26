#!/usr/bin/env python3
"""invoice-check - the errors on a GST invoice sheet that stop it being filed.

Reads a CSV of invoices and reports the rows a buyer or an accountant will
bounce: a GSTIN that is not the right shape, an HSN that is not 4, 6 or 8
digits, a rate that is not a GST slab, CGST and IGST on the same line, tax
that does not match the rate, a total that does not add up, a duplicate
invoice number, a date that is not a date. No dependencies, no network.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import sys
from datetime import date

SLABS = (0, 5, 12, 18, 28)
TOLERANCE_PAISE = 100  # one rupee, for rounding on the invoice
REQUIRED = ("invoice_no", "date", "gstin", "hsn", "taxable", "rate", "cgst", "sgst", "igst", "total")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONEY_RE = re.compile(r"^-?\d+(\.\d{1,2})?$")


class UserError(Exception):
    """Something the person running the tool can fix."""


def money(text):
    whole, _, frac = str(text).partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])


def rupees(paise):
    return "%d.%02d" % (paise // 100, paise % 100)


def plural(count, word, many=None):
    return "%d %s" % (count, word if count == 1 else (many or word + "s"))


def parse_row(record, number):
    """Return the row as numbers, or raise UserError naming the line."""
    for column in REQUIRED:
        if not record.get(column):
            raise UserError("line %d: no value in the %r column" % (number, column))
    if not DATE_RE.match(record["date"]):
        raise UserError("line %d: date %r is not YYYY-MM-DD" % (number, record["date"]))
    try:
        date.fromisoformat(record["date"])
    except ValueError:
        raise UserError("line %d: date %r is not a real date" % (number, record["date"]))
    for column in ("taxable", "cgst", "sgst", "igst", "total"):
        if not MONEY_RE.match(record[column]):
            raise UserError("line %d: %s %r is not an amount" % (number, column, record[column]))
    if not MONEY_RE.match(record["rate"]):
        raise UserError("line %d: rate %r is not a number" % (number, record["rate"]))
    return record


def findings_for(record, seen_numbers):
    found = []
    gstin = record["gstin"].strip().upper()
    if not GSTIN_RE.match(gstin):
        found.append("GSTIN SHAPE: %r is not 15 characters in the GSTIN pattern" % record["gstin"])
    else:
        state = int(gstin[:2])
        if state < 1 or state > 38:
            found.append("GSTIN STATE: %r starts with state code %02d, outside 01-38" % (gstin, state))
    hsn = record["hsn"].strip()
    if not hsn.isdigit() or len(hsn) not in (4, 6, 8):
        found.append("HSN: %r is not 4, 6 or 8 digits" % record["hsn"])
    rate = money(record["rate"])
    if rate % 100 != 0 or rate // 100 not in SLABS:
        found.append("RATE: %s%% is not a GST slab (%s)" % (rupees(rate), ", ".join("%d" % s for s in SLABS)))
    cgst, sgst, igst = money(record["cgst"]), money(record["sgst"]), money(record["igst"])
    if igst and (cgst or sgst):
        found.append("MIXED TAX: IGST and CGST or SGST on the same invoice")
    taxable = money(record["taxable"])
    expected = taxable * rate // 10000
    charged = cgst + sgst + igst
    if abs(charged - expected) > TOLERANCE_PAISE:
        found.append(
            "TAX: %s on %s at %s%% should be about %s"
            % (rupees(charged), rupees(taxable), rupees(rate), rupees(expected))
        )
    total = money(record["total"])
    if abs(total - (taxable + charged)) > TOLERANCE_PAISE:
        found.append(
            "TOTAL: %s + %s is %s, the invoice says %s"
            % (rupees(taxable), rupees(charged), rupees(taxable + charged), rupees(total))
        )
    number = record["invoice_no"].strip()
    if number in seen_numbers:
        found.append("DUPLICATE: invoice number %r already used on line %d" % (number, seen_numbers[number]))
    else:
        seen_numbers[number] = len(seen_numbers) + 1
    return found


def check_file(path):
    if not os.path.exists(path):
        raise UserError("error: no file %r" % path)
    with io.open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise UserError("error: %s is empty" % path)
        names = [name.strip().lower() for name in reader.fieldnames]
        missing = [name for name in REQUIRED if name not in names]
        if missing:
            raise UserError("error: %s is missing the column(s): %s" % (path, ", ".join(missing)))
        lines = []
        seen = {}
        rows = 0
        clean = 0
        for number, raw in enumerate(reader, start=2):
            record = {}
            for key, value in raw.items():
                if key is None:
                    continue
                record[key.strip().lower()] = (value or "").strip()
            if not any(record.values()):
                continue
            rows += 1
            record = parse_row(record, number)
            found = findings_for(record, seen)
            if not found:
                clean += 1
            for item in found:
                lines.append("  line %d %s: %s" % (number, record["invoice_no"], item))
    return rows, clean, lines


def cmd_check(args):
    rows, clean, lines = check_file(args.file)
    if rows == 0:
        raise UserError("error: %s has no invoice rows" % args.file)
    if not lines:
        return ["%s, %s clean" % (plural(rows, "invoice"), plural(rows, "row"))]
    header = "%s, %s clean, %s with findings" % (
        plural(rows, "invoice"),
        plural(clean, "row"),
        plural(rows - clean, "row"),
    )
    return [header] + lines


def build_parser():
    parser = argparse.ArgumentParser(
        prog="invoice-check",
        description="The errors on a GST invoice sheet that stop it being filed.",
    )
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check", help="a CSV of invoices")
    check.add_argument("file")
    check.set_defaults(func=cmd_check)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help(sys.stderr)
        return 2
    try:
        for line in args.func(args):
            print(line)
    except UserError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

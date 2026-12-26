# invoice-check

The errors on a GST invoice sheet that stop it being filed: a GSTIN that is the wrong shape, an HSN that is the wrong length, a rate that is not a slab, CGST and IGST on the same line, tax that does not match the rate, a total that does not add up, a duplicate invoice number.

One Python file, no dependencies, no network, no state, and no clock reads.

## The problem

Razorpay's Fix My Itch list carries this one in **B2B Services**: "Why do micro-SMEs waste 10+ hours weekly on invoice management?", itch score 67.5. Checked on the live list on **2026-12-26** (`razorpay.com/m/fix-my-itch`, ALL PROBLEMS, B2B Services filter).

The list is curated by Razorpay from what people submitted. The score is theirs, not a demand survey, and this repo does not claim the problem is big or that anyone asked for this tool.

Most of that time is not typing. It is the back and forth after a buyer's accounts team bounces a sheet: the GSTIN is one character short, the HSN is three digits, the tax on a 18% line was worked out at 17%. This tool reads the sheet you already have and lists those rows before anyone else does.

## What it does

```
python3 invoice_check.py check invoices.csv
```

One command, one CSV, one report. The CSV needs these columns:

`invoice_no, date, gstin, hsn, taxable, rate, cgst, sgst, igst, total`

Amounts may be plain numbers with up to two decimals. Dates must be `YYYY-MM-DD`. Nothing else is written, changed or stored.

## Quick start

```
$ python3 invoice_check.py check invoices.csv
6 invoices, 1 row clean, 5 rows with findings
  line 3 INV-102: TOTAL: 5000.00 + 900.00 is 5900.00, the invoice says 5500.00
  line 4 INV-103: HSN: '847' is not 4, 6 or 8 digits
  line 5 INV-104: MIXED TAX: IGST and CGST or SGST on the same invoice
  line 6 INV-105: GSTIN SHAPE: '27AABCU9603R1Z' is not 15 characters in the GSTIN pattern
  line 6 INV-105: RATE: 17.00% is not a GST slab (0, 5, 12, 18, 28)
  line 7 INV-101: DUPLICATE: invoice number 'INV-101' already used on line 1
```

## What each finding means

| Finding | The rule applied |
| --- | --- |
| `GSTIN SHAPE` | 15 characters in the GSTIN pattern: 2 digits, 5 letters, 4 digits, a letter, an alphanumeric, `Z`, an alphanumeric |
| `GSTIN STATE` | the first two digits are a state code between 01 and 38 |
| `HSN` | 4, 6 or 8 digits |
| `RATE` | 0, 5, 12, 18 or 28 percent, the GST slabs |
| `MIXED TAX` | IGST on the same invoice as CGST or SGST |
| `TAX` | CGST + SGST + IGST within one rupee of taxable x rate |
| `TOTAL` | the total within one rupee of taxable + tax |
| `DUPLICATE` | the same invoice number on an earlier line |

A row that breaks several rules lists each one separately. One rupee of slack is allowed on tax and total, because invoices round.

## Limits

- **Shape, not validity.** A GSTIN that passes the pattern can still be wrong: this tool does not compute the GSTIN check digit, and it does not check the number against the GST portal. The README says so instead of implying a verification.
- The slab list (0, 5, 12, 18, 28) is the common set. A notification that adds a special rate will show up as `RATE` until you edit the constant, which is one line at the top of the file.
- It checks the arithmetic the invoice claims, not whether the tax treatment was right: exempt goods, reverse charge, exports and composition schemes are not modelled.
- The duplicate check is within one file only.
- It reads the CSV as given. A sheet where a comma sits inside a number will shift the columns, and the report will be wrong; the tool does not guess.
- No state: every run reads the file and prints, nothing is written.
- Python 3.9 or newer. No third-party packages.

## Landscape, checked 2026-12-26

None of these were used, tested or compared; they are what a search for this problem turns up, so that nobody mistakes this repo for the only option.

- **GST invoice and billing software** aimed at Indian small businesses, which generates invoices and validates them at the point of entry, usually with a subscription.
- **GSTIN and HSN lookup utilities** on the web, which check one number at a time by hand.

Those are for creating invoices or checking one value. This repo is for the sheet that already exists and has to be sent somewhere, and it is one file with no account, no upload and no network.

## Tests

```
python -m unittest -v
```

20 tests, standard library only. They cover a clean sheet, blank lines, the one-rupee slack, each finding on its own (total, HSN, mixed tax, GSTIN shape, state code, rate, tax, duplicate), two findings on one row, the header counts, a missing column, an empty value, a bad and an impossible date, a bad amount, a missing file and a sheet with no rows.

CI runs the same suite on ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. Copyright (c) 2026 Mehul Jhabak.

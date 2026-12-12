"""Summary of a downloaded export, as JSON (end-to-end helper).

    python read-export.py FILE

PDF: {"pages": n, "text": [text of each page]}. Workbook: {"sheets": [names], "rtl": [...]}.
"""

import json
import sys

path = sys.argv[1]
if path.endswith(".pdf"):
    from pypdf import PdfReader

    reader = PdfReader(path)
    summary = {"pages": len(reader.pages), "text": [p.extract_text() for p in reader.pages]}
else:
    from openpyxl import load_workbook

    wb = load_workbook(path)
    summary = {
        "sheets": wb.sheetnames,
        "rtl": [bool(ws.sheet_view.rightToLeft) for ws in wb.worksheets],
    }
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))

"""Turn an RFQ file into a list of non-blank text rows, without any model."""

from pathlib import Path

import openpyxl
import pypdf


class UnreadableRfq(Exception):
    """The file gives no text we can rely on."""


def read_rows(path: Path) -> list[str]:
    reader = {".txt": _text, ".pdf": _pdf, ".xlsx": _excel}.get(path.suffix.lower())
    if reader is None:
        raise UnreadableRfq(f"unsupported file type: {path.suffix}")
    rows = [row.strip() for row in reader(path) if row.strip()]
    if not rows:
        raise UnreadableRfq("no text found in the file")
    return rows


def _text(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig").splitlines()


def _pdf(path: Path) -> list[str]:
    rows = []
    for number, page in enumerate(pypdf.PdfReader(path).pages, 1):
        text = page.extract_text(extraction_mode="layout")
        if not text.strip():
            # a scanned page would otherwise vanish from the draft without a trace
            raise UnreadableRfq(f"page {number} has no text (scanned image?)")
        rows.extend(text.splitlines())
    return rows


def _excel(path: Path) -> list[str]:
    values = openpyxl.load_workbook(path, data_only=True)
    formulas = openpyxl.load_workbook(path)
    rows = []
    for sheet in values:
        for cells, raw in zip(sheet.iter_rows(), formulas[sheet.title].iter_rows()):
            # a formula with no saved result is shown as the formula, not dropped
            shown = [c.value if c.value is not None else r.value for c, r in zip(cells, raw)]
            if any(v is not None for v in shown):
                rows.append(" | ".join("" if v is None else str(v) for v in shown))
    return rows

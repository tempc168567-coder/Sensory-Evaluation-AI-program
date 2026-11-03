"""Excel (.xlsx) import of attribute rows via openpyxl.

Expected header row (case-insensitive, order-independent):
  term            required  — the attribute name
  modality        optional  — free text (aroma, taste, texture, ...)
  definition      optional  — free text
  display_order   optional  — integer position within the target lexicon
  term_<lang>     optional  — any number of columns, e.g. term_zh, term_en
                              -> merged into term_localized[lang]
  anchor_<key>    optional  — any number of columns, e.g. anchor_low, anchor_high
                              -> merged into anchors[key]
"""
from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import Any


@dataclass
class AttributeImportRow:
    row: int  # 1-indexed Excel row number (header is row 1, so data starts at 2)
    term: str
    modality: str | None = None
    definition: str | None = None
    display_order: int | None = None
    term_localized: dict[str, str] = field(default_factory=dict)
    anchors: dict[str, Any] = field(default_factory=dict)


def _normalize_header(raw: Any) -> str:
    return str(raw or "").strip().lower().replace(" ", "_")


def _cell_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def parse_attribute_rows(contents: bytes) -> list[AttributeImportRow]:
    """Parse an uploaded .xlsx file into attribute rows.

    Raises ValueError if the file can't be read as an .xlsx workbook, or the
    header row is missing a 'term' column. Blank rows (no term and no other
    populated cell) are silently skipped — they don't count toward total_rows.
    """
    from openpyxl import load_workbook

    try:
        wb = load_workbook(BytesIO(contents), data_only=True, read_only=True)
    except Exception as exc:
        raise ValueError(f"Could not read file as .xlsx: {exc}") from exc

    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_cells = next(rows_iter)
    except StopIteration as exc:
        raise ValueError("Workbook is empty") from exc

    headers = [_normalize_header(h) for h in header_cells]
    if "term" not in headers:
        raise ValueError("Header row must include a 'term' column")

    term_langs = [
        h.removeprefix("term_") for h in headers if h.startswith("term_") and h != "term"
    ]
    anchor_keys = [
        h.removeprefix("anchor_") for h in headers if h.startswith("anchor_") and h != "anchor"
    ]

    rows: list[AttributeImportRow] = []
    for excel_row_no, raw_cells in enumerate(rows_iter, start=2):
        by_header = dict(zip(headers, raw_cells, strict=False))

        term = _cell_str(by_header.get("term"))
        if term is None and not any(_cell_str(v) for v in raw_cells):
            continue  # fully blank row — not an import attempt

        term_localized = {
            lang: val
            for lang in term_langs
            if (val := _cell_str(by_header.get(f"term_{lang}"))) is not None
        }
        anchors = {
            key: val
            for key in anchor_keys
            if (val := _cell_str(by_header.get(f"anchor_{key}"))) is not None
        }

        display_order: int | None
        try:
            # float() first so a cell like 3.0 (or the string "3.0") still parses.
            display_order = int(float(by_header.get("display_order")))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            display_order = None

        rows.append(AttributeImportRow(
            row=excel_row_no,
            term=term or "",
            modality=_cell_str(by_header.get("modality")),
            definition=_cell_str(by_header.get("definition")),
            display_order=display_order,
            term_localized=term_localized,
            anchors=anchors,
        ))

    return rows


def build_attribute_import_template() -> bytes:
    """A blank .xlsx with the expected header row and one example row."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    headers = [
        "term", "modality", "definition",
        "term_zh", "term_en", "anchor_low", "anchor_high", "display_order",
    ]
    example = [
        "vanilla", "aroma", "Sweet, creamy vanilla aroma",
        "香草", "vanilla", "none", "strong", "1",
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Attributes"
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.append(example)
    ws.freeze_panes = "A2"
    for i, name in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(len(name) + 4, 30))

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()

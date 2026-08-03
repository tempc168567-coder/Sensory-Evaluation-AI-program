"""Excel (.xlsx) export of flat response data via openpyxl."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID


def rows_to_xlsx(rows: list[dict[str, Any]], sheet_title: str = "Responses") -> bytes:
    """Render mapping rows into a single-sheet workbook, keeping numeric types."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title

    if not rows:
        ws.append(["no data"])
    else:
        fieldnames = list(rows[0].keys())
        ws.append(fieldnames)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append([_coerce_cell(row.get(k)) for k in fieldnames])
        ws.freeze_panes = "A2"
        for i, name in enumerate(fieldnames, start=1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(len(name) + 4, 40))

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _coerce_cell(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        # openpyxl rejects tz-aware datetimes
        return v.replace(tzinfo=None) if v.tzinfo else v
    if isinstance(v, (date, UUID)):
        return str(v)
    return str(v)

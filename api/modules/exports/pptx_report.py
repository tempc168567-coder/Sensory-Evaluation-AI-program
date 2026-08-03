"""PowerPoint (.pptx) report generator.

Renders an analysis result into presentation slides generically: scalar result
fields become a key-metrics table, list-of-dict fields become one table slide
each (paginated), nested dict tables (e.g. descriptive stats) become matrix
tables. Long numeric series (curves, grids) are skipped with a note — charts
remain in the PDF report.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any

from pptx import Presentation  # type: ignore[import]
from pptx.dml.color import RGBColor  # type: ignore[import]
from pptx.util import Inches, Pt  # type: ignore[import]

from .docx_report import _METHOD_LABELS

_SLIDE_W_IN = 13.333
_SLIDE_H_IN = 7.5
_ROWS_PER_SLIDE = 12
_MAX_COLS = 10
_HEADER_COLOR = RGBColor(0x1E, 0x40, 0xAF)


def _fmt(v: Any, decimals: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        return f"{v:.{decimals}f}".rstrip("0").rstrip(".")
    return str(v)


def _add_title_slide(prs: Presentation, title: str, subtitle: str) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = title
    if len(slide.placeholders) > 1:
        slide.placeholders[1].text = subtitle


def _add_table_slide(
    prs: Presentation,
    heading: str,
    headers: list[str],
    rows: list[list[str]],
) -> None:
    """One slide with a heading and a table; caller paginates rows."""
    slide = prs.slides.add_slide(prs.slide_layouts[5])  # title only
    slide.shapes.title.text = heading

    n_rows = len(rows) + 1
    n_cols = len(headers)
    left, top = Inches(0.5), Inches(1.4)
    width = Inches(_SLIDE_W_IN - 1.0)
    height = Inches(min(0.35 * n_rows, _SLIDE_H_IN - 2.0))

    shape = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    table = shape.table

    for ci, h in enumerate(headers):
        cell = table.cell(0, ci)
        cell.text = h
        para = cell.text_frame.paragraphs[0]
        para.font.bold = True
        para.font.size = Pt(12)
        para.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _HEADER_COLOR

    for ri, row in enumerate(rows, start=1):
        for ci, val in enumerate(row):
            cell = table.cell(ri, ci)
            cell.text = val
            cell.text_frame.paragraphs[0].font.size = Pt(11)


def _paginated_table_slides(
    prs: Presentation,
    heading: str,
    headers: list[str],
    rows: list[list[str]],
) -> None:
    if not rows:
        return
    pages = [rows[i:i + _ROWS_PER_SLIDE] for i in range(0, len(rows), _ROWS_PER_SLIDE)]
    for pi, page in enumerate(pages):
        title = heading if len(pages) == 1 else f"{heading} ({pi + 1}/{len(pages)})"
        _add_table_slide(prs, title, headers, page)


def _humanize(key: str) -> str:
    return key.replace("_", " ").title()


def _is_scalar(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int, float, str))


def _list_of_dicts_table(name: str, items: list[dict[str, Any]]) -> tuple[list[str], list[list[str]]]:
    headers: list[str] = []
    for item in items:
        for k in item:
            if k not in headers:
                headers.append(k)
    headers = headers[:_MAX_COLS]
    rows = [[_fmt(item.get(h)) for h in headers] for item in items]
    return [_humanize(h) for h in headers], rows


def _matrix_table(matrix: dict[str, dict[str, Any]]) -> tuple[list[str], list[list[str]]]:
    """dict[row_label, dict[col_label, value]] → headers + rows."""
    col_labels: list[str] = []
    for row in matrix.values():
        for k in row:
            if k not in col_labels:
                col_labels.append(k)
    col_labels = col_labels[:_MAX_COLS - 1]
    headers = [""] + col_labels
    rows = [
        [str(row_label)] + [_fmt(row.get(c)) for c in col_labels]
        for row_label, row in matrix.items()
    ]
    return headers, rows


def render_analysis_pptx(
    analysis: dict[str, Any],
    study_title: str = "",
    study_code: str = "",
    deployment_name: str = "",
) -> bytes:
    method = str(analysis.get("method", ""))
    params: dict[str, Any] = analysis.get("parameters") or {}
    result: dict[str, Any] = analysis.get("result") or {}

    prs = Presentation()
    prs.slide_width = Inches(_SLIDE_W_IN)
    prs.slide_height = Inches(_SLIDE_H_IN)

    method_label = _METHOD_LABELS.get(method, method)
    subtitle_bits = [b for b in (
        f"{study_title} ({study_code})" if study_code else study_title,
        deployment_name,
        analysis.get("created_at", ""),
    ) if b]
    _add_title_slide(prs, method_label, "  ·  ".join(subtitle_bits))

    if params:
        rows = [[_humanize(k), _fmt(v)] for k, v in params.items() if _is_scalar(v)]
        _paginated_table_slides(prs, "Parameters", ["Parameter", "Value"], rows)

    # Key scalar metrics
    scalar_rows = [
        [_humanize(k), _fmt(v)]
        for k, v in result.items()
        if _is_scalar(v) and k not in ("method", "error")
    ]
    if scalar_rows:
        _paginated_table_slides(prs, "Key Results", ["Metric", "Value"], scalar_rows)

    skipped: list[str] = []
    for key, value in result.items():
        if _is_scalar(value) or key in ("method", "error"):
            continue
        heading = _humanize(key)
        if isinstance(value, list) and value and all(isinstance(i, dict) for i in value):
            headers, rows = _list_of_dicts_table(key, value)
            _paginated_table_slides(prs, heading, headers, rows)
        elif isinstance(value, dict) and value and all(isinstance(v, dict) for v in value.values()):
            headers, rows = _matrix_table(value)
            _paginated_table_slides(prs, heading, headers, rows)
        elif isinstance(value, dict) and value and all(_is_scalar(v) for v in value.values()):
            rows = [[str(k), _fmt(v)] for k, v in value.items()]
            _paginated_table_slides(prs, heading, ["Key", "Value"], rows)
        else:
            skipped.append(heading)

    if skipped:
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "Notes"
        box = slide.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(_SLIDE_W_IN - 1.0), Inches(2.0))
        tf = box.text_frame
        tf.text = (
            "Series data not shown as tables: " + ", ".join(skipped) + ". "
            "See the PDF report for charts."
        )
        tf.paragraphs[0].font.size = Pt(14)

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()

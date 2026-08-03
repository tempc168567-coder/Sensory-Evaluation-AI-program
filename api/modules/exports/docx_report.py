"""Word (.docx) report generator.

Produces a structured Word document from analysis or study-version data.
Charts are not embedded (Word does not support SVG); a note directs readers
to the PDF version for visual outputs.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any

from docx import Document  # type: ignore[import]
from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore[import]
from docx.oxml.ns import qn  # type: ignore[import]
from docx.shared import Pt, RGBColor  # type: ignore[import]


_METHOD_LABELS: dict[str, str] = {
    "binomial_discrimination": "Binomial Discrimination",
    "dprime_thurstonian": "d′ Thurstonian Model",
    "descriptive_stats": "Descriptive Statistics",
    "anova_oneway": "One-way ANOVA",
    "anova_mixed": "Mixed-model ANOVA (QDA)",
    "cata_cochran": "CATA — Cochran's Q",
    "correspondence_analysis": "CATA — Correspondence Analysis",
    "jar_penalty": "JAR — Penalty Analysis",
    "spider_plot": "Spider Plot (QDA)",
    "pca": "PCA Biplot (QDA)",
    "tds_dominance_curves": "TDS — Dominance Curves",
    "tcata_curves": "TCATA — Citation Proportion Curves",
    "ti_parameters": "TI — Parameters & Mean Curve",
    "dfc": "Difference from Control (Dunnett)",
    "friedman_rank": "Friedman Rank Test",
    "bradley_terry": "Bradley-Terry Model",
    "preference_mapping": "External Preference Mapping (PREFMAP)",
    "mfa": "Multiple Factor Analysis (MFA)",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt(v: Any, decimals: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{decimals}f}"
    return str(v)


def _blue(doc: Document) -> RGBColor:  # noqa: ARG001
    return RGBColor(0x1E, 0x40, 0xAF)


def _set_col_widths(table: Any, widths_pt: list[int]) -> None:
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            if i < len(widths_pt):
                cell.width = Pt(widths_pt[i])


def _add_meta(doc: Document, **kv: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    for key, val in kv.items():
        run = p.add_run(f"{key}: ")
        run.bold = True
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
        p.add_run(val + "   ").font.size = Pt(10)


def _add_table_from_rows(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
) -> None:
    if not rows:
        doc.add_paragraph("(No data)").runs[0].font.color.rgb = RGBColor(0x9C, 0xA3, 0xAF)
        return
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = h
        run = hdr_cells[i].paragraphs[0].runs[0]
        run.bold = True
        run.font.size = Pt(9)
    for ri, row in enumerate(rows):
        cells = table.rows[ri + 1].cells
        for ci, val in enumerate(row):
            cells[ci].text = val
            cells[ci].paragraphs[0].runs[0].font.size = Pt(9)
    doc.add_paragraph()


def _chart_note(doc: Document) -> None:
    p = doc.add_paragraph("📊  Charts are available in the PDF version of this report.")
    p.runs[0].font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
    p.runs[0].font.italic = True
    p.runs[0].font.size = Pt(9)
    doc.add_paragraph()


# ── Per-method renderers ──────────────────────────────────────────────────────

def _write_binomial(doc: Document, result: dict, params: dict) -> None:
    doc.add_heading("Discrimination Test", 2)
    _add_table_from_rows(doc, ["Metric", "Value"], [
        ["N Total",     str(result.get("n_total", "—"))],
        ["N Correct",   str(result.get("n_correct", "—"))],
        ["Chance Level", str(params.get("chance_level", "—"))],
        ["p-value",     _fmt(result.get("p_value"))],
        ["Significant", "Yes" if result.get("significant") else "No"],
        ["d′",          _fmt(result.get("d_prime"), 3) if result.get("d_prime") is not None else "—"],
    ])


def _write_descriptive(doc: Document, result: dict) -> None:
    doc.add_heading("Descriptive Statistics", 2)
    rows = [
        [r.get("question_code", "—"), r.get("sample_internal_code", "—"),
         str(r.get("n", "—")), _fmt(r.get("mean"), 3), _fmt(r.get("sd"), 3)]
        for r in (result.get("tables") or [])
    ]
    _add_table_from_rows(doc, ["Question", "Sample", "N", "Mean", "SD"], rows)


def _write_anova(doc: Document, result: dict) -> None:
    doc.add_heading("One-way ANOVA", 2)
    _add_table_from_rows(doc, ["Metric", "Value"], [
        ["F-statistic", _fmt(result.get("f_statistic"))],
        ["p-value",     _fmt(result.get("p_value"))],
        ["Significant", "Yes" if result.get("significant") else "No"],
    ])
    _chart_note(doc)
    descriptive: dict = result.get("descriptive") or {}
    if descriptive:
        doc.add_heading("Sample Means", 3)
        _add_table_from_rows(doc, ["Sample", "Mean", "SD", "N"], [
            [s, _fmt(v.get("mean"), 3), _fmt(v.get("sd"), 3), str(v.get("n", "—"))]
            for s, v in descriptive.items()
        ])
    tukey: list = result.get("tukey_hsd") or []
    if tukey:
        doc.add_heading("Tukey HSD Post-hoc", 3)
        _add_table_from_rows(doc, ["Group 1", "Group 2", "Δ Mean", "p_adj", "Sig"], [
            [r.get("group1", "—"), r.get("group2", "—"),
             _fmt(r.get("mean_diff"), 3), _fmt(r.get("p_adj"), 4),
             "✓" if r.get("significant") else "—"]
            for r in tukey
        ])


def _write_anova_mixed(doc: Document, result: dict) -> None:
    doc.add_heading("Mixed-model ANOVA (QDA)", 2)
    rm_table: list = result.get("rm_anova") or []
    _add_table_from_rows(doc, ["Source", "F", "df1", "df2", "p (GG-corr)", "η²"], [
        [r.get("Source", "—"), _fmt(r.get("F"), 3), str(r.get("ddof1", "—")),
         str(r.get("ddof2", "—")),
         _fmt(r.get("p-GG-corr") or r.get("p-unc"), 4),
         _fmt(r.get("ng2") or r.get("np2"), 4)]
        for r in rm_table
    ])
    descriptive: dict = result.get("descriptive") or {}
    if descriptive:
        doc.add_heading("Sample Means", 3)
        _add_table_from_rows(doc, ["Sample", "Mean", "SD", "N"], [
            [s, _fmt(v.get("mean"), 3), _fmt(v.get("sd"), 3), str(v.get("n", "—"))]
            for s, v in descriptive.items()
        ])
    posthoc: list = result.get("posthoc") or []
    if posthoc:
        doc.add_heading("Post-hoc (Holm)", 3)
        _add_table_from_rows(doc, ["A", "B", "Mean A", "Mean B", "p-corr", "Sig"], [
            [r.get("A", "—"), r.get("B", "—"),
             _fmt(r.get("mean(A)"), 3), _fmt(r.get("mean(B)"), 3),
             _fmt(r.get("p-corr") or r.get("p-unc"), 4),
             "✓" if r.get("significant") else "—"]
            for r in posthoc
        ])


def _write_cata(doc: Document, result: dict) -> None:
    doc.add_heading("CATA — Cochran's Q", 2)
    samples: list = result.get("samples") or []
    terms: list = result.get("terms") or []
    freq_table: dict = result.get("frequency_table") or {}
    cochran_q: dict = result.get("cochran_q") or {}
    doc.add_paragraph(
        f"Frequency table: {len(terms)} terms × {len(samples)} samples · "
        f"N panelists = {result.get('n_panelists', '—')}"
    ).runs[0].font.size = Pt(10)
    headers = ["Term"] + samples + ["Q", "p", "Sig"]
    rows = []
    for term in terms:
        q = cochran_q.get(term) or {}
        row = [term]
        for s in samples:
            freq = freq_table.get(term, {}).get(s, 0)
            row.append(f"{freq * 100:.0f}%")
        row += [_fmt(q.get("Q_statistic"), 2), _fmt(q.get("p_value"), 3),
                "✓" if q.get("significant") else "—"]
        rows.append(row)
    _add_table_from_rows(doc, headers, rows)


def _write_jar(doc: Document, result: dict) -> None:
    doc.add_heading("JAR — Penalty Analysis", 2)
    _chart_note(doc)
    samples: list = result.get("samples") or []
    results: dict = result.get("results") or {}
    rows = []
    for sample in samples:
        sr = results.get(sample) or {}
        for dir_key, dir_label in [("too_little", "Too little"), ("too_much", "Too much")]:
            g = sr.get(dir_key) or {}
            rows.append([
                sample, dir_label,
                _fmt(g.get("proportion"), 2),
                _fmt(g.get("penalty_drop"), 3),
                _fmt(g.get("p_value"), 4),
                "✓" if g.get("significant") else "—",
            ])
    _add_table_from_rows(doc, ["Sample", "Direction", "Proportion", "Penalty Drop", "p-value", "Sig"], rows)


def _write_tds(doc: Document, result: dict) -> None:
    doc.add_heading("TDS — Dominance Curves", 2)
    _chart_note(doc)
    samples: list = result.get("samples") or []
    attributes: list = result.get("attributes") or []
    dominance_rates: dict = result.get("dominance_rates") or {}
    sig_band: dict = result.get("significance_band") or {}
    rows = []
    for sample in samples:
        for attr in attributes:
            rates: list = (dominance_rates.get(sample) or {}).get(attr) or []
            if rates:
                peak = max(rates)
                rows.append([sample, attr, _fmt(peak, 3),
                              "✓" if peak > (sig_band.get("upper", 1)) else "—"])
    _add_table_from_rows(doc, ["Sample", "Attribute", "Peak Rate", "Above Threshold"], rows)


def _write_ti(doc: Document, result: dict) -> None:
    doc.add_heading("TI — Parameters", 2)
    _chart_note(doc)
    samples: list = result.get("samples") or []
    params_by: dict = result.get("parameters") or {}
    rows = [
        [s,
         f"{_fmt(p.get('Imax_mean'), 3)} ±{_fmt(p.get('Imax_sd'), 3)}",
         f"{_fmt(p.get('Tmax_mean'), 2)} ±{_fmt(p.get('Tmax_sd'), 2)}",
         f"{_fmt(p.get('AUC_mean'), 1)} ±{_fmt(p.get('AUC_sd'), 1)}",
         _fmt(p.get("onset_slope_mean"), 3),
         _fmt(p.get("decay_slope_mean"), 3)]
        for s in samples if (p := params_by.get(s) or {})
    ]
    _add_table_from_rows(
        doc,
        ["Sample", "Imax (mean±SD)", "Tmax s (mean±SD)", "AUC (mean±SD)", "Onset slope", "Decay slope"],
        rows,
    )


def _write_analysis_body(doc: Document, method: str, result: dict, params: dict) -> None:
    dispatch = {
        "binomial_discrimination": lambda: _write_binomial(doc, result, params),
        "dprime_thurstonian":      lambda: _write_binomial(doc, result, params),
        "descriptive_stats":       lambda: _write_descriptive(doc, result),
        "anova_oneway":            lambda: _write_anova(doc, result),
        "anova_mixed":             lambda: _write_anova_mixed(doc, result),
        "cata_cochran":            lambda: _write_cata(doc, result),
        "jar_penalty":             lambda: _write_jar(doc, result),
        "tds_dominance_curves":    lambda: _write_tds(doc, result),
        "ti_parameters":           lambda: _write_ti(doc, result),
    }
    fn = dispatch.get(method)
    if fn:
        fn()
    else:
        doc.add_paragraph(
            f"Analysis type '{method}' — see PDF version for full visualisation."
        ).runs[0].font.color.rgb = RGBColor(0x9C, 0xA3, 0xAF)


# ── Public API ────────────────────────────────────────────────────────────────

def render_analysis_docx(
    analysis: dict[str, Any],
    study_title: str = "",
    study_code: str = "",
    deployment_name: str = "",
) -> bytes:
    doc = Document()
    method = analysis.get("method", "")
    method_label = _METHOD_LABELS.get(method, method)
    created_at = (analysis.get("created_at") or "")[:16].replace("T", " ")

    h = doc.add_heading(study_title or "Analysis Report", 0)
    h.runs[0].font.color.rgb = _blue(doc)

    _add_meta(doc,
              Code=study_code,
              Method=method_label,
              **({f"Deployment": deployment_name} if deployment_name else {}),
              Generated=created_at)
    doc.add_paragraph()

    _write_analysis_body(doc, method, analysis.get("result") or {}, analysis.get("parameters") or {})

    p = doc.add_paragraph(f"Generated by Sensory Platform · {created_at}")
    p.runs[0].font.size = Pt(8)
    p.runs[0].font.color.rgb = RGBColor(0x9C, 0xA3, 0xAF)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def render_study_report_docx(
    study_title: str,
    study_code: str,
    study_method: str,
    version_no: int,
    generated_at: str,
    questions: list[dict],
    samples: list[dict],
    analyses: list[dict],
) -> bytes:
    doc = Document()
    now_str = generated_at[:16].replace("T", " ")

    h = doc.add_heading(study_title or "Study Report", 0)
    h.runs[0].font.color.rgb = _blue(doc)

    _add_meta(doc, Code=study_code, Method=study_method,
              Version=f"v{version_no}", Generated=now_str)
    doc.add_paragraph()

    doc.add_heading("Questions", 1)
    _add_table_from_rows(
        doc,
        ["#", "Type", "Prompt", "Per-sample"],
        [[str(q.get("order_no", "")), q.get("type", "—"), q.get("prompt", "—"),
          "Yes" if q.get("per_sample") else "No"]
         for q in questions],
    )

    doc.add_heading("Samples", 1)
    _add_table_from_rows(
        doc,
        ["Internal Code", "Blind Code"],
        [[s.get("internal_code", "—"), s.get("default_blind_code", "—") or "—"]
         for s in samples],
    )

    completed = [a for a in analyses if a.get("status") == "completed" and a.get("result")]
    if completed:
        doc.add_heading("Analyses", 1)
        for a in completed:
            method = a.get("method", "")
            label = _METHOD_LABELS.get(method, method)
            comp_at = (a.get("completed_at") or a.get("created_at") or "")[:16].replace("T", " ")
            doc.add_paragraph(f"Completed: {comp_at}").runs[0].font.size = Pt(9)
            _write_analysis_body(doc, method, a.get("result") or {}, a.get("parameters") or {})
            doc.add_paragraph()
    else:
        doc.add_paragraph("No completed analyses.").runs[0].font.color.rgb = RGBColor(0x9C, 0xA3, 0xAF)

    p = doc.add_paragraph(f"Generated by Sensory Platform · {now_str}")
    p.runs[0].font.size = Pt(8)
    p.runs[0].font.color.rgb = RGBColor(0x9C, 0xA3, 0xAF)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()

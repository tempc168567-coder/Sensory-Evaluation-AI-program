"""HTML report renderer for analysis results.

Generates a self-contained HTML document with inline SVG charts
suitable for PDF conversion via WeasyPrint.
"""
from __future__ import annotations

from typing import Any


# ── SVG chart generators ──────────────────────────────────────────────────────

def _anova_svg(descriptive: dict, max_val: float, width: int = 460, bar_h: int = 22, pad: int = 104) -> str:
    samples = list(descriptive.keys())
    h = max(len(samples) * (bar_h + 8) + 24, 40)
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {h}" width="{width}" height="{h}">']
    for i, sample in enumerate(samples):
        row = descriptive[sample]
        mean = float(row.get("mean") or 0)
        sd = float(row.get("sd") or 0)
        n = row.get("n", 0)
        y = i * (bar_h + 8) + 4
        inner_w = width - pad - 20
        bar_w = max(0, int((mean / max_val) * inner_w))
        sd_w = max(0, int((sd / max_val) * inner_w))
        lines.append(
            f'<text x="{pad - 6}" y="{y + bar_h // 2 + 4}" font-size="11" fill="#374151"'
            f' text-anchor="end" font-family="sans-serif">{sample}</text>'
        )
        lines.append(f'<rect x="{pad}" y="{y}" width="{inner_w}" height="{bar_h}" fill="#f3f4f6" rx="3"/>')
        if bar_w > 0:
            lines.append(f'<rect x="{pad}" y="{y}" width="{bar_w}" height="{bar_h}" fill="#3b82f6" rx="3"/>')
        if sd_w > 0:
            sx = pad + bar_w
            lines.append(f'<line x1="{sx}" y1="{y+4}" x2="{sx+sd_w}" y2="{y+4}" stroke="#1d4ed8" stroke-width="2"/>')
            lines.append(f'<line x1="{sx}" y1="{y+bar_h-4}" x2="{sx+sd_w}" y2="{y+bar_h-4}" stroke="#1d4ed8" stroke-width="2"/>')
            lines.append(f'<line x1="{sx+sd_w}" y1="{y+4}" x2="{sx+sd_w}" y2="{y+bar_h-4}" stroke="#1d4ed8" stroke-width="2"/>')
        label = f"{mean:.2f}" + (f" ±{sd:.2f}" if sd else "") + f" (n={n})"
        lines.append(
            f'<text x="{pad + bar_w + sd_w + 5}" y="{y + bar_h // 2 + 4}"'
            f' font-size="10" fill="#374151" font-family="sans-serif">{label}</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines)


def _ca_biplot_svg(row_coords: dict, col_coords: dict, explained: list, width: int = 460, height: int = 340) -> str:
    pad = 48
    all_x = [c[0] for c in row_coords.values()] + [c[0] for c in col_coords.values()]
    all_y = [c[1] for c in row_coords.values()] + [c[1] for c in col_coords.values()]
    if not all_x:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="40"><text x="10" y="25" font-family="sans-serif" font-size="12" fill="#6b7280">No coordinates available</text></svg>'

    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)
    x_range = x_max - x_min or 1
    y_range = y_max - y_min or 1

    def to_x(v: float) -> float:
        return pad + ((v - x_min) / x_range) * (width - 2 * pad)

    def to_y(v: float) -> float:
        return height - pad - ((v - y_min) / y_range) * (height - 2 * pad)

    ox, oy = to_x(0), to_y(0)
    d1 = f'{explained[0]*100:.1f}%' if len(explained) > 0 else "—"
    d2 = f'{explained[1]*100:.1f}%' if len(explained) > 1 else "—"

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
        f' style="border:1px solid #e5e7eb;background:#fafafa;border-radius:6px">',
        f'<line x1="{ox:.1f}" y1="{pad-8}" x2="{ox:.1f}" y2="{height-pad+8}" stroke="#d1d5db" stroke-width="1" stroke-dasharray="4 3"/>',
        f'<line x1="{pad-8}" y1="{oy:.1f}" x2="{width-pad+8}" y2="{oy:.1f}" stroke="#d1d5db" stroke-width="1" stroke-dasharray="4 3"/>',
        f'<text x="{width//2}" y="{height-8}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif">Dim 1 ({d1})</text>',
        f'<text x="12" y="{height//2}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif"'
        f' transform="rotate(-90,12,{height//2})">Dim 2 ({d2})</text>',
    ]
    for label, coords in col_coords.items():
        cx, cy = to_x(coords[0]), to_y(coords[1])
        lines += [
            f'<line x1="{cx-5:.1f}" y1="{cy-5:.1f}" x2="{cx+5:.1f}" y2="{cy+5:.1f}" stroke="#f97316" stroke-width="2"/>',
            f'<line x1="{cx+5:.1f}" y1="{cy-5:.1f}" x2="{cx-5:.1f}" y2="{cy+5:.1f}" stroke="#f97316" stroke-width="2"/>',
            f'<text x="{cx+7:.1f}" y="{cy-4:.1f}" font-size="9" fill="#c2410c" font-family="sans-serif">{label}</text>',
        ]
    for label, coords in row_coords.items():
        cx, cy = to_x(coords[0]), to_y(coords[1])
        lines += [
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="7" fill="#3b82f6" fill-opacity="0.85" stroke="#1d4ed8" stroke-width="1"/>',
            f'<text x="{cx+10:.1f}" y="{cy+4:.1f}" font-size="10" fill="#1d4ed8" font-weight="600" font-family="sans-serif">{label}</text>',
        ]
    lines.append("</svg>")
    return "\n".join(lines)


def _jar_penalty_svg(points: list[dict], width: int = 440, height: int = 300) -> str:
    pad = 52
    PROP_THRESH, PEN_THRESH = 0.2, 1.0

    if not points:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="40"><text x="10" y="25" font-family="sans-serif" font-size="12" fill="#6b7280">No penalty data</text></svg>'

    max_prop = max((p["proportion"] for p in points), default=0)
    max_prop = max(max_prop, PROP_THRESH + 0.05, 0.5)
    max_pen = max((p["penalty"] for p in points), default=0)
    max_pen = max(max_pen, PEN_THRESH + 0.2, 2.0)

    def to_x(v: float) -> float:
        return pad + (v / max_prop) * (width - 2 * pad)

    def to_y(v: float) -> float:
        return height - pad - (v / max_pen) * (height - 2 * pad)

    tx, ty = to_x(PROP_THRESH), to_y(PEN_THRESH)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
        f' style="border:1px solid #e5e7eb;background:#fafafa;border-radius:6px">',
        f'<line x1="{pad}" y1="{pad-8}" x2="{pad}" y2="{height-pad+8}" stroke="#9ca3af" stroke-width="1"/>',
        f'<line x1="{pad-8}" y1="{height-pad}" x2="{width-pad+8}" y2="{height-pad}" stroke="#9ca3af" stroke-width="1"/>',
        f'<line x1="{tx:.1f}" y1="{pad}" x2="{tx:.1f}" y2="{height-pad}" stroke="#ef4444" stroke-width="1" stroke-dasharray="4 3" opacity="0.6"/>',
        f'<line x1="{pad}" y1="{ty:.1f}" x2="{width-pad}" y2="{ty:.1f}" stroke="#ef4444" stroke-width="1" stroke-dasharray="4 3" opacity="0.6"/>',
        f'<rect x="{tx:.1f}" y="{pad}" width="{width-pad-tx:.1f}" height="{ty-pad:.1f}" fill="#fee2e2" opacity="0.3"/>',
        f'<text x="{width//2}" y="{height-8}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif">Proportion non-JAR</text>',
        f'<text x="12" y="{height//2}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif"'
        f' transform="rotate(-90,12,{height//2})">Penalty Drop</text>',
    ]
    for p in points:
        cx, cy = to_x(p["proportion"]), to_y(p["penalty"])
        color = "#ef4444" if p.get("significant") else "#6b7280"
        lines += [
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{color}" fill-opacity="0.7" stroke="{color}" stroke-width="1"/>',
            f'<text x="{cx+8:.1f}" y="{cy+4:.1f}" font-size="9" fill="{color}" font-family="sans-serif">{p.get("id","")}</text>',
        ]
    lines.append("</svg>")
    return "\n".join(lines)


# ── HTML template ─────────────────────────────────────────────────────────────

_BASE_CSS = """
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       margin: 0; padding: 0; color: #111; font-size: 13px; }
.page { max-width: 760px; margin: 0 auto; padding: 32px 40px; }
h1 { font-size: 22px; color: #1e40af; margin: 0 0 4px; }
h2 { font-size: 15px; color: #1e40af; margin: 28px 0 10px;
     border-bottom: 2px solid #dbeafe; padding-bottom: 4px; }
h3 { font-size: 13px; color: #374151; margin: 14px 0 6px; font-weight: 600; }
.meta { color: #6b7280; font-size: 12px; margin-bottom: 24px; }
.meta span { margin-right: 18px; }
.stat-row { display: flex; flex-wrap: wrap; gap: 12px 24px; padding: 10px 14px;
            background: #f9fafb; border-radius: 6px; margin-bottom: 14px; }
.stat-label { font-size: 10px; font-weight: 700; color: #6b7280;
              text-transform: uppercase; letter-spacing: .04em; display: block; }
.stat-value { font-size: 15px; font-weight: 700; color: #111; }
.stat-green .stat-value { color: #16a34a; }
.stat-red   .stat-value { color: #dc2626; }
table { width: 100%; border-collapse: collapse; font-size: 11px; margin-bottom: 12px; }
th { padding: 5px 8px; text-align: left; background: #f9fafb;
     border-bottom: 1px solid #e5e7eb; font-weight: 600; color: #374151; white-space: nowrap; }
td { padding: 4px 8px; border-bottom: 1px solid #f3f4f6; }
.sig-row td  { background: #f0fdf4; }
.warn-row td { background: #fefce8; }
.chart-label { margin: 6px 0; font-size: 10px; font-weight: 700; color: #6b7280;
               text-transform: uppercase; letter-spacing: .04em; }
.footnote { font-size: 10px; color: #9ca3af; margin-top: 4px; }
hr.divider { border: none; border-top: 1px solid #e5e7eb; margin: 20px 0; }
@media print { .page { padding: 16px 20px; } }
"""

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
    "ti_parameters": "TI — Parameters & Mean Curve",
    "friedman_rank": "Friedman Rank Test",
    "bradley_terry": "Bradley-Terry Model",
    "preference_mapping": "External Preference Mapping (PREFMAP)",
    "mfa": "Multiple Factor Analysis (MFA)",
}


def _apply_template(base_css: str, org_template: dict | None) -> tuple[str, str]:
    """Return (css, header_html) after applying org overrides."""
    css = base_css
    header = ""
    if org_template:
        if org_template.get("css_override"):
            css = base_css + "\n" + org_template["css_override"]
        if org_template.get("header_html"):
            header = org_template["header_html"]
    return css, header


def render_analysis_html(
    analysis: dict[str, Any],
    study_title: str = "",
    study_code: str = "",
    deployment_name: str = "",
    org_template: dict | None = None,
) -> str:
    method = analysis.get("method", "")
    result: dict = analysis.get("result") or {}
    params: dict = analysis.get("parameters") or {}
    created_at = (analysis.get("created_at") or "")[:16].replace("T", " ")
    method_label = _METHOD_LABELS.get(method, method)

    dep_span = (
        f"<span>Deployment: <strong>{deployment_name}</strong></span>"
        if deployment_name else ""
    )

    body = _render_result(method, result, params)
    css, header_html = _apply_template(_BASE_CSS, org_template)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Report — {study_title}</title>
<style>{css}</style>
</head>
<body>
<div class="page">
  {header_html}
  <h1>{study_title or "Analysis Report"}</h1>
  <div class="meta">
    <span>Code: <strong>{study_code}</strong></span>
    <span>Method: <strong>{method_label}</strong></span>
    {dep_span}
    <span>Generated: {created_at}</span>
  </div>
  <hr class="divider">
  {body}
  <hr class="divider">
  <p class="footnote">Generated by Sensory Platform · {created_at}</p>
</div>
</body>
</html>"""


# ── Per-method renderers ──────────────────────────────────────────────────────

def _fmt(v: Any, decimals: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{decimals}f}"
    return str(v)


def _render_result(method: str, result: dict, params: dict) -> str:
    dispatch = {
        "binomial_discrimination": _render_binomial,
        "dprime_thurstonian": _render_binomial,
        "descriptive_stats": _render_descriptive,
        "anova_oneway": _render_anova,
        "anova_mixed": _render_anova_mixed,
        "cata_cochran": _render_cata,
        "correspondence_analysis": _render_ca,
        "jar_penalty": _render_jar,
        "spider_plot": _render_spider,
        "pca": _render_pca,
        "tds_dominance_curves": _render_tds,
        "ti_parameters": _render_ti,
    }
    fn = dispatch.get(method)
    if fn:
        return fn(result, params) if method in ("binomial_discrimination", "dprime_thurstonian") else fn(result)
    return "<p>No visualization available for this analysis type.</p>"


def _render_binomial(result: dict, params: dict) -> str:
    n_total = result.get("n_total", "—")
    n_correct = result.get("n_correct", "—")
    p_value = result.get("p_value")
    significant = result.get("significant")
    d_prime = result.get("d_prime")
    chance = params.get("chance_level", "—")

    sig_class = "stat-green" if significant else "stat-red"
    sig_val = ("Yes ✓" if significant else "No") if significant is not None else "—"
    dprime_html = (
        f'<div class="stat"><span class="stat-label">d′</span>'
        f'<span class="stat-value">{_fmt(d_prime, 3)}</span></div>'
        if d_prime is not None else ""
    )

    return f"""
<h2>Discrimination Test</h2>
<div class="stat-row">
  <div class="stat"><span class="stat-label">N Total</span><span class="stat-value">{n_total}</span></div>
  <div class="stat"><span class="stat-label">N Correct</span><span class="stat-value">{n_correct}</span></div>
  <div class="stat"><span class="stat-label">Chance Level</span><span class="stat-value">{chance}</span></div>
  <div class="stat"><span class="stat-label">p-value</span><span class="stat-value">{_fmt(p_value)}</span></div>
  <div class="stat {sig_class}"><span class="stat-label">Significant</span><span class="stat-value">{sig_val}</span></div>
  {dprime_html}
</div>"""


def _render_descriptive(result: dict) -> str:
    tables = result.get("tables") or []
    rows = "".join(
        f"<tr>"
        f"<td>{row.get('question_code','—')}</td>"
        f"<td>{row.get('sample_internal_code','—')}</td>"
        f"<td>{row.get('n','—')}</td>"
        f"<td>{_fmt(row.get('mean'),3)}</td>"
        f"<td>{_fmt(row.get('sd'),3)}</td>"
        f"</tr>"
        for row in tables
    )
    return f"""
<h2>Descriptive Statistics</h2>
<table>
  <thead><tr><th>Question</th><th>Sample</th><th>N</th><th>Mean</th><th>SD</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""


def _render_anova(result: dict) -> str:
    descriptive: dict = result.get("descriptive") or {}
    tukey: list = result.get("tukey_hsd") or []
    f_stat = result.get("f_statistic")
    p_value = result.get("p_value")
    significant = result.get("significant")

    sig_class = "stat-green" if significant else "stat-red"
    sig_val = ("Yes ✓" if significant else "No") if significant is not None else "—"

    samples = list(descriptive.keys())
    max_val = max(
        (float(descriptive[s].get("mean") or 0) + float(descriptive[s].get("sd") or 0) for s in samples),
        default=0.01,
    ) or 0.01
    chart = _anova_svg(descriptive, max_val) if descriptive else ""

    tukey_rows = "".join(
        f'<tr {"class=\"sig-row\"" if row.get("significant") else ""}>'
        f'<td>{row.get("group1","—")}</td>'
        f'<td>{row.get("group2","—")}</td>'
        f'<td>{("+" if (row.get("mean_diff") or 0) > 0 else "")}{_fmt(row.get("mean_diff"),3)}</td>'
        f'<td>{_fmt(row.get("p_adj"),4)}</td>'
        f'<td>{"✓" if row.get("significant") else "—"}</td>'
        f'</tr>'
        for row in tukey
    )
    tukey_section = (
        f'<h3>Tukey HSD Post-hoc</h3>'
        f'<table><thead><tr><th>Group 1</th><th>Group 2</th><th>Δ Mean</th><th>p_adj</th><th>Sig</th></tr></thead>'
        f'<tbody>{tukey_rows}</tbody></table>'
        f'<p class="footnote">Green rows = statistically significant difference (α &lt; 0.05)</p>'
        if tukey_rows else ""
    )

    return f"""
<h2>One-way ANOVA</h2>
<div class="stat-row">
  <div class="stat"><span class="stat-label">F-statistic</span><span class="stat-value">{_fmt(f_stat)}</span></div>
  <div class="stat"><span class="stat-label">p-value</span><span class="stat-value">{_fmt(p_value)}</span></div>
  <div class="stat {sig_class}"><span class="stat-label">Significant</span><span class="stat-value">{sig_val}</span></div>
</div>
<p class="chart-label">Mean Score by Sample</p>
{chart}
{tukey_section}"""


def _render_cata(result: dict) -> str:
    samples: list = result.get("samples") or []
    terms: list = result.get("terms") or []
    freq_table: dict = result.get("frequency_table") or {}
    cochran_q: dict = result.get("cochran_q") or {}
    n_panelists = result.get("n_panelists", "—")

    terms_sorted = sorted(
        terms,
        key=lambda t: max((freq_table.get(t, {}).get(s, 0) for s in samples), default=0),
        reverse=True,
    )

    header = (
        "<th>Term</th>"
        + "".join(f"<th>{s}</th>" for s in samples)
        + "<th>Q</th><th>p</th><th>Sig</th>"
    )
    rows = ""
    for term in terms_sorted:
        q = cochran_q.get(term) or {}
        cls = 'class="warn-row"' if q.get("significant") else ""
        cells = ""
        for s in samples:
            freq = freq_table.get(term, {}).get(s, 0)
            intensity = round(freq * 220)
            bg = f"rgb({255 - intensity},{255 - round(intensity * 0.6)},255)"
            color = "#fff" if freq > 0.6 else "#374151"
            cells += f'<td style="background:{bg};color:{color};font-weight:600;text-align:center">{freq*100:.0f}%</td>'
        rows += (
            f'<tr {cls}>'
            f'<td style="font-weight:500">{term}</td>'
            f'{cells}'
            f'<td style="text-align:center">{_fmt(q.get("Q_statistic"),2)}</td>'
            f'<td style="text-align:center">{_fmt(q.get("p_value"),3)}</td>'
            f'<td style="text-align:center">{"✓" if q.get("significant") else "—"}</td>'
            f'</tr>'
        )

    return f"""
<h2>CATA — Cochran's Q</h2>
<p class="chart-label">Frequency Heatmap — {n_panelists} panelists · {len(samples)} samples · {len(terms)} terms</p>
<div style="overflow-x:auto">
<table><thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table>
</div>
<p class="footnote">Cell colour intensity = selection frequency. Yellow row = term differs significantly (Cochran's Q).</p>"""


def _render_ca(result: dict) -> str:
    row_coords: dict = result.get("row_coords") or {}
    col_coords: dict = result.get("col_coords") or {}
    explained: list = result.get("explained_inertia") or []
    total_inertia = result.get("total_inertia")

    d1 = f'{explained[0]*100:.1f}%' if len(explained) > 0 else "—"
    d2 = f'{explained[1]*100:.1f}%' if len(explained) > 1 else "—"
    chart = _ca_biplot_svg(row_coords, col_coords, explained)

    return f"""
<h2>Correspondence Analysis</h2>
<p class="chart-label">CA Biplot — Dim 1 ({d1}) × Dim 2 ({d2})</p>
{chart}
<p class="footnote">● Samples (blue) · × Terms (orange). Proximity indicates association.
Total inertia: {_fmt(total_inertia,4)} · Explained: {d1} + {d2}</p>"""


def _render_jar(result: dict) -> str:
    samples: list = result.get("samples") or []
    results: dict = result.get("results") or {}

    points: list[dict] = []
    for sample in samples:
        sr = results.get(sample) or {}
        for dir_key, symbol in [("too_little", "↓"), ("too_much", "↑")]:
            g = sr.get(dir_key) or {}
            prop = float(g.get("proportion") or 0)
            penalty = g.get("penalty_drop")
            if penalty is not None and prop > 0:
                points.append({
                    "id": f"{sample} {symbol}",
                    "proportion": prop,
                    "penalty": float(penalty),
                    "significant": bool(g.get("significant")),
                })

    chart = _jar_penalty_svg(points)

    rows = ""
    for sample in samples:
        sr = results.get(sample) or {}
        for dir_key, dir_label in [("too_little", "Too little"), ("too_much", "Too much")]:
            g = sr.get(dir_key) or {}
            cls = 'class="sig-row"' if g.get("significant") else ""
            rows += (
                f'<tr {cls}>'
                f'<td>{sample}</td>'
                f'<td>{dir_label}</td>'
                f'<td>{_fmt(g.get("proportion"),2)}</td>'
                f'<td>{_fmt(g.get("penalty_drop"),3)}</td>'
                f'<td>{_fmt(g.get("p_value"),4)}</td>'
                f'<td>{"✓" if g.get("significant") else "—"}</td>'
                f'</tr>'
            )

    return f"""
<h2>JAR — Penalty Analysis</h2>
<p class="chart-label">Penalty Map</p>
{chart}
<p class="footnote">Points in the top-right quadrant (high proportion &amp; high penalty drop) require reformulation.</p>
<h3>Penalty Summary</h3>
<table>
  <thead><tr><th>Sample</th><th>Direction</th><th>Proportion</th><th>Penalty Drop</th><th>p-value</th><th>Sig</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""


# ── Additional renderers ──────────────────────────────────────────────────────

def _render_anova_mixed(result: dict) -> str:
    rm_table: list = result.get("rm_anova") or []
    descriptive: dict = result.get("descriptive") or {}
    posthoc: list = result.get("posthoc") or []

    rm_rows = "".join(
        f'<tr><td>{r.get("Source","—")}</td><td>{_fmt(r.get("F"),3)}</td>'
        f'<td>{r.get("ddof1","—")}</td><td>{r.get("ddof2","—")}</td>'
        f'<td>{_fmt(r.get("p-GG-corr") or r.get("p-unc"),4)}</td>'
        f'<td>{_fmt(r.get("ng2") or r.get("np2"),4)}</td></tr>'
        for r in rm_table
    )
    ph_rows = "".join(
        f'<tr {"class=\"sig-row\"" if r.get("significant") else ""}>'
        f'<td>{r.get("A","—")}</td><td>{r.get("B","—")}</td>'
        f'<td>{_fmt(r.get("mean(A)"),3)}</td><td>{_fmt(r.get("mean(B)"),3)}</td>'
        f'<td>{_fmt(r.get("p-corr") or r.get("p-unc"),4)}</td>'
        f'<td>{"✓" if r.get("significant") else "—"}</td></tr>'
        for r in posthoc
    )
    desc_rows = "".join(
        f'<tr><td>{s}</td><td>{_fmt(v.get("mean"),3)}</td><td>{_fmt(v.get("sd"),3)}</td><td>{v.get("n","—")}</td></tr>'
        for s, v in descriptive.items()
    )
    return f"""
<h2>Mixed-model ANOVA (QDA)</h2>
<h3>RM-ANOVA Table</h3>
<table><thead><tr><th>Source</th><th>F</th><th>df1</th><th>df2</th><th>p (GG-corr)</th><th>η²</th></tr></thead>
<tbody>{rm_rows or "<tr><td colspan='6' style='color:#9ca3af'>—</td></tr>"}</tbody></table>
<h3>Sample Means</h3>
<table><thead><tr><th>Sample</th><th>Mean</th><th>SD</th><th>N</th></tr></thead>
<tbody>{desc_rows or "<tr><td colspan='4' style='color:#9ca3af'>—</td></tr>"}</tbody></table>
{"<h3>Post-hoc (Holm)</h3><table><thead><tr><th>A</th><th>B</th><th>Mean A</th><th>Mean B</th><th>p-corr</th><th>Sig</th></tr></thead><tbody>" + ph_rows + "</tbody></table>" if ph_rows else ""}"""


def _spider_svg(samples: list, attributes: list, data: dict, max_val: float, width: int = 460) -> str:
    import math
    n = len(attributes)
    if n < 3:
        return ""
    cx, cy, r = width // 2, width // 2, width // 2 - 40
    angles = [math.pi / 2 - 2 * math.pi * i / n for i in range(n)]
    COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]

    def pt(attr_idx: int, val: float) -> tuple[float, float]:
        a = angles[attr_idx]
        scale = (val / max_val) if max_val else 0
        return cx + r * scale * math.cos(a), cy - r * scale * math.sin(a)

    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {width}" width="{width}" height="{width}">']
    for lvl in [0.25, 0.5, 0.75, 1.0]:
        pts = " ".join(f"{cx + r*lvl*math.cos(a):.1f},{cy - r*lvl*math.sin(a):.1f}" for a in angles)
        lines.append(f'<polygon points="{pts}" fill="none" stroke="#e5e7eb" stroke-width="1"/>')
    for i, a in enumerate(angles):
        lines.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r*math.cos(a):.1f}" y2="{cy - r*math.sin(a):.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        ax, ay = cx + (r + 18) * math.cos(a), cy - (r + 18) * math.sin(a)
        anchor = "middle" if abs(math.cos(a)) < 0.3 else ("start" if math.cos(a) > 0 else "end")
        lines.append(f'<text x="{ax:.1f}" y="{ay:.1f}" text-anchor="{anchor}" font-size="10" fill="#374151" font-family="sans-serif">{attributes[i]}</text>')

    for si, sample in enumerate(samples):
        vals = [float(data.get(sample, {}).get(attr, 0) or 0) for attr in attributes]
        pts_list = [pt(i, v) for i, v in enumerate(vals)]
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts_list)
        color = COLORS[si % len(COLORS)]
        lines.append(f'<polygon points="{pts_str}" fill="{color}" fill-opacity="0.15" stroke="{color}" stroke-width="2"/>')
        for (x, y) in pts_list:
            lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')

    legend_y = width - 20
    for si, sample in enumerate(samples):
        color = COLORS[si % len(COLORS)]
        lx = 12 + si * 90
        lines += [
            f'<circle cx="{lx+6}" cy="{legend_y}" r="5" fill="{color}"/>',
            f'<text x="{lx+14}" y="{legend_y+4}" font-size="10" fill="#374151" font-family="sans-serif">{sample}</text>',
        ]
    lines.append("</svg>")
    return "\n".join(lines)


def _render_spider(result: dict) -> str:
    samples: list = result.get("samples") or []
    attributes: list = result.get("attributes") or []
    data: dict = result.get("data") or {}
    scale_max = float(result.get("scale_max") or 15)
    chart = _spider_svg(samples, attributes, data, scale_max) if samples and attributes else ""
    return f"""
<h2>Spider Plot (QDA)</h2>
{chart}
<p class="footnote">{len(samples)} samples · {len(attributes)} attributes · scale max = {scale_max}</p>"""


def _pca_biplot_svg(sample_coords: dict, loadings: dict, explained: list, width: int = 460, height: int = 360) -> str:
    import math
    pad = 50
    all_x = [c[0] for c in sample_coords.values()] + [c[0] for c in loadings.values()]
    all_y = [c[1] for c in sample_coords.values()] + [c[1] for c in loadings.values()]
    if not all_x:
        return ""
    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)
    x_r = (x_max - x_min) or 1
    y_r = (y_max - y_min) or 1

    def tx(v: float) -> float: return pad + (v - x_min) / x_r * (width - 2 * pad)
    def ty(v: float) -> float: return height - pad - (v - y_min) / y_r * (height - 2 * pad)

    ox, oy = tx(0), ty(0)
    d1 = f'{explained[0]*100:.1f}%' if explained else "—"
    d2 = f'{explained[1]*100:.1f}%' if len(explained) > 1 else "—"
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
        f' style="border:1px solid #e5e7eb;background:#fafafa;border-radius:6px">',
        f'<line x1="{ox:.1f}" y1="{pad-8}" x2="{ox:.1f}" y2="{height-pad+8}" stroke="#d1d5db" stroke-width="1" stroke-dasharray="4 3"/>',
        f'<line x1="{pad-8}" y1="{oy:.1f}" x2="{width-pad+8}" y2="{oy:.1f}" stroke="#d1d5db" stroke-width="1" stroke-dasharray="4 3"/>',
        f'<text x="{width//2}" y="{height-8}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif">PC1 ({d1})</text>',
        f'<text x="12" y="{height//2}" text-anchor="middle" font-size="11" fill="#6b7280" font-family="sans-serif" transform="rotate(-90,12,{height//2})">PC2 ({d2})</text>',
    ]
    for attr, coords in loadings.items():
        ex, ey = tx(coords[0]), ty(coords[1])
        lines += [
            f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#f97316" stroke-width="1.5" marker-end="url(#arr)"/>',
            f'<text x="{ex+6:.1f}" y="{ey-4:.1f}" font-size="9" fill="#c2410c" font-family="sans-serif">{attr}</text>',
        ]
    for sample, coords in sample_coords.items():
        sx, sy = tx(coords[0]), ty(coords[1])
        lines += [
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="7" fill="#3b82f6" fill-opacity="0.85" stroke="#1d4ed8" stroke-width="1"/>',
            f'<text x="{sx+10:.1f}" y="{sy+4:.1f}" font-size="10" fill="#1d4ed8" font-weight="600" font-family="sans-serif">{sample}</text>',
        ]
    lines.append("</svg>")
    return "\n".join(lines)


def _render_pca(result: dict) -> str:
    sample_coords: dict = result.get("sample_coords") or {}
    loadings: dict = result.get("loadings") or {}
    explained: list = result.get("explained_variance") or []
    n_panelists = result.get("n_panelists", "—")
    chart = _pca_biplot_svg(sample_coords, loadings, explained)
    d1 = f'{explained[0]*100:.1f}%' if explained else "—"
    d2 = f'{explained[1]*100:.1f}%' if len(explained) > 1 else "—"
    return f"""
<h2>PCA Biplot (QDA)</h2>
{chart}
<p class="footnote">● Samples (blue) · arrows = attribute loadings (orange). PC1 {d1} · PC2 {d2} · {n_panelists} panelists</p>"""


def _render_tds(result: dict) -> str:
    samples: list = result.get("samples") or []
    attributes: list = result.get("attributes") or []
    dominance_rates: dict = result.get("dominance_rates") or {}
    sig_band = result.get("significance_band") or {}
    chance_rate = result.get("chance_rate")

    rows = ""
    for sample in samples:
        sample_data: dict = dominance_rates.get(sample) or {}
        for attr in attributes:
            rates: list = sample_data.get(attr) or []
            if rates:
                peak = max(rates)
                rows += (
                    f'<tr><td>{sample}</td><td>{attr}</td>'
                    f'<td style="text-align:center">{_fmt(peak, 3)}</td>'
                    f'<td style="text-align:center">{"✓" if peak > (sig_band.get("upper", 1)) else "—"}</td>'
                    f'</tr>'
                )

    return f"""
<h2>TDS — Dominance Curves</h2>
<p class="chart-label">{len(samples)} samples · {len(attributes)} attributes</p>
<table>
  <thead><tr><th>Sample</th><th>Attribute</th><th>Peak Dominance Rate</th><th>Above Threshold</th></tr></thead>
  <tbody>{rows or "<tr><td colspan='4' style='color:#9ca3af'>No data</td></tr>"}</tbody>
</table>
<p class="footnote">Chance rate = {_fmt(chance_rate, 3) if chance_rate else '—'}.
Upper significance threshold ≈ {_fmt(sig_band.get("upper"), 3) if sig_band.get("upper") else '—'}.</p>"""


def _render_ti(result: dict) -> str:
    samples: list = result.get("samples") or []
    params_by_sample: dict = result.get("parameters") or {}

    rows = ""
    for sample in samples:
        p: dict = params_by_sample.get(sample) or {}
        rows += (
            f'<tr><td>{sample}</td>'
            f'<td style="text-align:right">{_fmt(p.get("Imax_mean"),3)} ±{_fmt(p.get("Imax_sd"),3)}</td>'
            f'<td style="text-align:right">{_fmt(p.get("Tmax_mean"),2)} ±{_fmt(p.get("Tmax_sd"),2)}</td>'
            f'<td style="text-align:right">{_fmt(p.get("AUC_mean"),1)} ±{_fmt(p.get("AUC_sd"),1)}</td>'
            f'<td style="text-align:right">{_fmt(p.get("onset_slope_mean"),3)}</td>'
            f'<td style="text-align:right">{_fmt(p.get("decay_slope_mean"),3)}</td>'
            f'</tr>'
        )

    return f"""
<h2>TI — Parameters &amp; Mean Curve</h2>
<table>
  <thead><tr><th>Sample</th><th>Imax (mean±SD)</th><th>Tmax s (mean±SD)</th><th>AUC (mean±SD)</th><th>Onset slope</th><th>Decay slope</th></tr></thead>
  <tbody>{rows or "<tr><td colspan='6' style='color:#9ca3af'>No data</td></tr>"}</tbody>
</table>
<p class="footnote">All means reported across panelists. AUC in intensity·seconds.</p>"""


# ── Study-level report ────────────────────────────────────────────────────────

def render_study_report_html(
    study_title: str,
    study_code: str,
    study_method: str,
    version_no: int,
    generated_at: str,
    questions: list[dict],
    samples: list[dict],
    analyses: list[dict],
    org_template: dict | None = None,
) -> str:
    """Full study report combining all completed analyses."""
    now_str = generated_at[:16].replace("T", " ")
    css, header_html = _apply_template(_BASE_CSS, org_template)

    q_rows = "".join(
        f'<tr><td>{q.get("order_no","")}</td>'
        f'<td>{q.get("type","—")}</td>'
        f'<td>{q.get("prompt","—")}</td>'
        f'<td>{"✓" if q.get("per_sample") else "—"}</td></tr>'
        for q in questions
    )
    s_rows = "".join(
        f'<tr><td style="font-family:monospace">{s.get("internal_code","—")}</td>'
        f'<td style="color:#6b7280">{s.get("default_blind_code","—")}</td></tr>'
        for s in samples
    )

    analysis_sections = ""
    for a in analyses:
        if a.get("status") != "completed" or not a.get("result"):
            continue
        method = a.get("method", "")
        label = _METHOD_LABELS.get(method, method)
        params: dict = a.get("parameters") or {}
        completed = (a.get("completed_at") or "")[:16].replace("T", " ")
        body = _render_result(method, a.get("result") or {}, params)
        analysis_sections += f"""
<hr class="divider">
<h2>{label}</h2>
<p class="meta"><span>Completed: {completed}</span></p>
{body}"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Report — {study_title}</title>
<style>{css}</style>
</head>
<body>
<div class="page">
  {header_html}
  <h1>{study_title}</h1>
  <div class="meta">
    <span>Code: <strong>{study_code}</strong></span>
    <span>Method: <strong>{study_method}</strong></span>
    <span>Version: <strong>v{version_no}</strong></span>
    <span>Generated: {now_str}</span>
  </div>

  <h2>Questions</h2>
  <table><thead><tr><th>#</th><th>Type</th><th>Prompt</th><th>Per-sample</th></tr></thead>
  <tbody>{q_rows or "<tr><td colspan='4' style='color:#9ca3af'>—</td></tr>"}</tbody></table>

  <h2>Samples</h2>
  <table><thead><tr><th>Internal Code</th><th>Blind Code</th></tr></thead>
  <tbody>{s_rows or "<tr><td colspan='2' style='color:#9ca3af'>—</td></tr>"}</tbody></table>

  {analysis_sections or "<hr class='divider'><p style='color:#9ca3af'>No completed analyses.</p>"}

  <hr class="divider">
  <p class="footnote">Generated by Sensory Platform · {now_str}</p>
</div>
</body>
</html>"""


# ── PDF conversion ────────────────────────────────────────────────────────────

def html_to_pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError(
            "WeasyPrint is not installed. Add 'weasyprint' to requirements.txt."
        ) from exc
    return HTML(string=html).write_pdf()  # type: ignore[return-value]

"""Convert SOP_使用手冊.md to SOP_使用手冊.docx using python-docx."""
import re
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


SRC = Path(__file__).parent / "SOP_使用手冊.md"
DST = Path(__file__).parent / "SOP_使用手冊.docx"


def set_cell_bg(cell, hex_color: str):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def add_inline(para, text: str, bold=False, italic=False, code=False):
    """Add a run with optional formatting. Handles **bold** and `code` inline."""
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            run = para.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = para.add_run(part[1:-1])
            run.font.name = "Courier New"
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
        else:
            run = para.add_run(part)
            if bold:
                run.bold = True
            if italic:
                run.italic = True


def process_table(doc, lines):
    """Parse markdown table lines and add a Word table."""
    rows = []
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)

    if not rows:
        return

    # Remove separator row (---|---)
    data_rows = [r for r in rows if not all(re.match(r"^-+$", c) for c in r)]
    if not data_rows:
        return

    col_count = max(len(r) for r in data_rows)
    table = doc.add_table(rows=len(data_rows), cols=col_count)
    table.style = "Table Grid"

    for i, row in enumerate(data_rows):
        for j, cell_text in enumerate(row):
            if j >= col_count:
                break
            cell = table.cell(i, j)
            cell.text = ""
            para = cell.paragraphs[0]
            para.paragraph_format.space_before = Pt(2)
            para.paragraph_format.space_after = Pt(2)
            add_inline(para, cell_text)
            if i == 0:
                set_cell_bg(cell, "D6E4F0")
                for run in para.runs:
                    run.bold = True

    doc.add_paragraph()


def convert(src: Path, dst: Path):
    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1.2)
        section.right_margin = Inches(1.2)

    # Default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Microsoft JhengHei"
    font.size = Pt(10.5)

    lines = src.read_text(encoding="utf-8").splitlines()
    i = 0

    while i < len(lines):
        line = lines[i]

        # ── Horizontal rule ──────────────────────────────────────────────────
        if re.match(r"^---+$", line.strip()):
            para = doc.add_paragraph()
            pPr = para._p.get_or_add_pPr()
            pBdr = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "6")
            bottom.set(qn("w:space"), "1")
            bottom.set(qn("w:color"), "AAAAAA")
            pBdr.append(bottom)
            pPr.append(pBdr)
            i += 1
            continue

        # ── Headings ─────────────────────────────────────────────────────────
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            # strip markdown link anchors
            text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
            heading = doc.add_heading(level=min(level, 4))
            heading.clear()
            add_inline(heading, text)
            i += 1
            continue

        # ── Blockquote ───────────────────────────────────────────────────────
        if line.startswith("> "):
            content = line[2:]
            para = doc.add_paragraph(style="Quote")
            para.clear()
            add_inline(para, content)
            i += 1
            continue

        # ── Code block ───────────────────────────────────────────────────────
        if line.startswith("```"):
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            for cl in code_lines:
                para = doc.add_paragraph()
                para.paragraph_format.left_indent = Inches(0.3)
                para.paragraph_format.space_before = Pt(0)
                para.paragraph_format.space_after = Pt(0)
                run = para.add_run(cl if cl else " ")
                run.font.name = "Courier New"
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)
            doc.add_paragraph()
            continue

        # ── Table ────────────────────────────────────────────────────────────
        if line.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].startswith("|"):
                table_lines.append(lines[i])
                i += 1
            process_table(doc, table_lines)
            continue

        # ── Numbered list ────────────────────────────────────────────────────
        m = re.match(r"^(\d+)\.\s+(.*)", line)
        if m:
            content = m.group(2)
            para = doc.add_paragraph(style="List Number")
            para.clear()
            add_inline(para, content)
            i += 1
            continue

        # ── Bullet list ──────────────────────────────────────────────────────
        m = re.match(r"^[-*]\s+(.*)", line)
        if m:
            content = m.group(1)
            para = doc.add_paragraph(style="List Bullet")
            para.clear()
            add_inline(para, content)
            i += 1
            continue

        # ── Indented sub-list (3 spaces + -)  ────────────────────────────────
        m = re.match(r"^\s{2,}[-*]\s+(.*)", line)
        if m:
            content = m.group(1)
            para = doc.add_paragraph(style="List Bullet 2")
            para.clear()
            add_inline(para, content)
            i += 1
            continue

        # ── Indented numbered sub-list ───────────────────────────────────────
        m = re.match(r"^\s{2,}(\d+)\.\s+(.*)", line)
        if m:
            content = m.group(2)
            para = doc.add_paragraph(style="List Number 2")
            para.clear()
            add_inline(para, content)
            i += 1
            continue

        # ── Empty line ───────────────────────────────────────────────────────
        if line.strip() == "":
            i += 1
            continue

        # ── Normal paragraph ─────────────────────────────────────────────────
        para = doc.add_paragraph()
        add_inline(para, line.strip())
        i += 1

    doc.save(dst)
    print(f"Saved: {dst}")


if __name__ == "__main__":
    convert(SRC, DST)

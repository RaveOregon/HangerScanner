"""Render bom_draft.md to bom_draft.pdf (reportlab). Usage: python build_bom_pdf.py"""
import re, html
from pathlib import Path
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer

here = Path(__file__).parent
import argparse
ap = argparse.ArgumentParser()
ap.add_argument("--input", default=str(here / "bom_draft.md"))
ap.add_argument("--output", default=str(here / "bom_draft.pdf"))
args = ap.parse_args()
ss = getSampleStyleSheet()
body = ss["BodyText"]; body.fontSize = 9; body.leading = 11.5
cell = ParagraphStyle("c", parent=body, fontSize=6.5, leading=8, wordWrap="CJK")
cellb = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold")

def inline(t):
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`(.+?)`", r"<font face='Courier'>\1</font>", t)

def table(rows):
    data = [[Paragraph(inline(c), cellb if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
    n = len(rows[0]); W = 10.0 * 72
    if n == 9: w = [.07,.03,.12,.05,.05,.17,.28,.06,.06]
    else: w = [1 / n] * n
    t = Table(data, colWidths=[x * W for x in w], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0,0), (-1,-1), .4, colors.grey),
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#dde6f0")),
        ("VALIGN", (0,0), (-1,-1), "TOP")]))
    return t

story = []; rows = []
def flush():
    global rows
    if rows: story.extend([table(rows), Spacer(1, 6)]); rows = []
for line in Path(args.input).read_text(encoding="utf-8").splitlines():
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not all(re.fullmatch(r":?-+:?", c) for c in cells): rows.append(cells)
        continue
    flush()
    if not line.strip(): continue
    m = re.match(r"(#+) (.*)", line)
    if m:
        story.append(Paragraph(inline(m[2]), ss[f"Heading{min(len(m[1]),3)}"])); continue
    if line.startswith("- "):
        story.append(Paragraph("&bull; " + inline(line[2:]), body, )); continue
    story.append(Paragraph(inline(line), body))
flush()
def foot(c, d):
    c.saveState(); c.setFont("Helvetica", 7)
    c.drawString(36, 20, "DRAFT - not a hardware selection. Quote-only [Q] and estimated [E] prices are labeled."); c.drawRightString(756, 20, f"Page {d.page}"); c.restoreState()
SimpleDocTemplate(args.output, pagesize=landscape(letter), leftMargin=36, rightMargin=36,
                  topMargin=36, bottomMargin=36, title="Hangar Scan Draft BOM").build(story, onFirstPage=foot, onLaterPages=foot)

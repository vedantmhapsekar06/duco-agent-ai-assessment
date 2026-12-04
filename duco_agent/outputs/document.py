"""One document model, rendered to both Markdown and PDF."""

from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def _register_fonts():
    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", str(_FONTS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(_FONTS / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")


def to_markdown(blocks) -> str:
    out = []
    for kind, content in blocks:
        if kind == "title":
            out.append(f"# {content}")
        elif kind == "heading":
            out.append(f"## {content}")
        elif kind == "text":
            out.append(content)
        elif kind == "bullets":
            out.append("\n".join(f"- {item}" for item in content))
        elif kind == "table":
            head, *rows = [[str(c).replace("|", "/") for c in row] for row in content]
            table = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            table += ["| " + " | ".join(r) + " |" for r in rows]
            out.append("\n".join(table))
        else:
            raise ValueError(f"unknown block {kind}")
    return "\n\n".join(out) + "\n"


def to_pdf(blocks, path: Path):
    _register_fonts()
    body = ParagraphStyle("body", fontName="DejaVu", fontSize=9, leading=12.5, spaceAfter=3)
    cell = ParagraphStyle("cell", parent=body, fontSize=8, leading=10, spaceAfter=0)
    title = ParagraphStyle("title", parent=body, fontName="DejaVu-Bold", fontSize=13, leading=17, spaceAfter=6)
    heading = ParagraphStyle("heading", parent=body, fontName="DejaVu-Bold", fontSize=10, leading=14, spaceBefore=5)
    width = A4[0] - 36 * mm
    story = []
    for kind, content in blocks:
        if kind == "table":
            columns = len(content[0])
            weights = [max(11, min(45, max(len(str(r[i])) for r in content))) for i in range(columns)]
            table = Table(
                [[Paragraph(escape(str(c)), cell) for c in row] for row in content],
                colWidths=[width * w / sum(weights) for w in weights], repeatRows=1,
            )
            table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8b8b8")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story += [table, Spacer(1, 5)]
        elif kind == "bullets":
            story += [Paragraph(f"• {escape(item)}", body) for item in content]
        else:
            style = {"title": title, "heading": heading, "text": body}[kind]
            story.append(Paragraph(escape(content).replace("\n", "<br/>"), style))
    SimpleDocTemplate(
        str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=14 * mm
    ).build(story)


def write(blocks, stem: Path):
    markdown = stem.with_suffix(".md")
    markdown.write_text(to_markdown(blocks), encoding="utf-8")
    pdf = stem.with_suffix(".pdf")
    to_pdf(blocks, pdf)
    return [markdown, pdf]

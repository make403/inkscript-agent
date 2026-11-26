from __future__ import annotations

import html
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "InkScript 墨剧工坊客户端使用手册-v0.2.3.md"
OUTPUT = ROOT / "docs" / "InkScript 墨剧工坊客户端使用手册-v0.2.3.pdf"

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))


def inline_markup(text: str) -> str:
    value = html.escape(text)
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    value = re.sub(
        r"`(.+?)`",
        r'<font name="STSong-Light" color="#284B6E">\1</font>',
        value,
    )
    return value


def make_styles():
    styles = getSampleStyleSheet()
    return {
        "body": ParagraphStyle(
            "BodyCN",
            parent=styles["BodyText"],
            fontName="STSong-Light",
            fontSize=10.5,
            leading=16,
            spaceAfter=7,
            textColor=colors.black,
        ),
        "h1": ParagraphStyle(
            "Heading1CN",
            parent=styles["Heading1"],
            fontName="STSong-Light",
            fontSize=18,
            leading=24,
            spaceBefore=12,
            spaceAfter=10,
            textColor=colors.black,
        ),
        "h2": ParagraphStyle(
            "Heading2CN",
            parent=styles["Heading2"],
            fontName="STSong-Light",
            fontSize=14,
            leading=20,
            spaceBefore=10,
            spaceAfter=7,
            textColor=colors.black,
        ),
        "h3": ParagraphStyle(
            "Heading3CN",
            parent=styles["Heading3"],
            fontName="STSong-Light",
            fontSize=12,
            leading=18,
            spaceBefore=8,
            spaceAfter=6,
            textColor=colors.black,
        ),
        "list": ParagraphStyle(
            "ListCN",
            parent=styles["BodyText"],
            fontName="STSong-Light",
            fontSize=10.5,
            leading=15,
            leftIndent=14,
            firstLineIndent=-10,
            spaceAfter=5,
        ),
        "cell": ParagraphStyle(
            "CellCN",
            parent=styles["BodyText"],
            fontName="STSong-Light",
            fontSize=9.2,
            leading=13,
            spaceAfter=0,
        ),
        "cover_title": ParagraphStyle(
            "CoverTitleCN",
            parent=styles["Title"],
            fontName="STSong-Light",
            fontSize=28,
            leading=38,
            alignment=TA_CENTER,
            textColor=colors.black,
        ),
        "cover": ParagraphStyle(
            "CoverCN",
            parent=styles["BodyText"],
            fontName="STSong-Light",
            fontSize=12,
            leading=20,
            alignment=TA_CENTER,
            textColor=colors.black,
        ),
    }


class ManualDocTemplate(BaseDocTemplate):
    def __init__(self, filename, **kwargs):
        super().__init__(filename, **kwargs)
        frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height,
            id="manual-frame",
        )
        self.addPageTemplates(PageTemplate(id="manual", frames=[frame], onPage=self.draw_page))

    def draw_page(self, canvas, doc):
        canvas.saveState()
        canvas.setFont("STSong-Light", 8.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawCentredString(letter[0] / 2, 1.15 * cm, str(doc.page))
        canvas.restoreState()


def parse_table(lines, index):
    rows = []
    while index < len(lines) and lines[index].strip().startswith("|"):
        rows.append([cell.strip() for cell in lines[index].strip().strip("|").split("|")])
        index += 1
    if len(rows) >= 2 and all(re.fullmatch(r":?-{3,}:?", cell) for cell in rows[1]):
        rows.pop(1)
    return rows, index


def make_table(rows, styles):
    data = [[Paragraph(inline_markup(cell), styles["cell"]) for cell in row] for row in rows]
    table = Table(
        data,
        colWidths=[None] * len(rows[0]),
        repeatRows=1,
        hAlign="CENTER",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9EAF7")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FB")]),
            ]
        )
    )
    return table


def build():
    styles = make_styles()
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    story = [
        Spacer(1, 5 * cm),
        Paragraph("InkScript 墨剧工坊客户端使用手册", styles["cover_title"]),
        Spacer(1, 1.2 * cm),
        Paragraph("版本 0.2.3", styles["cover"]),
        Paragraph("安装、配置与使用全流程", styles["cover"]),
        Spacer(1, 2 * cm),
        Paragraph("2026年10月12日", styles["cover"]),
        PageBreak(),
    ]

    index = 0
    first_heading = True
    while index < len(lines):
        raw = lines[index].rstrip()
        text = raw.strip()
        if not text:
            index += 1
            continue
        if text.startswith("|") and index + 1 < len(lines) and lines[index + 1].strip().startswith("|"):
            rows, index = parse_table(lines, index)
            story.append(make_table(rows, styles))
            story.append(Spacer(1, 8))
            continue
        if text == "---":
            story.append(PageBreak())
            index += 1
            continue
        heading = re.match(r"^(#{1,3})\s+(.+)$", text)
        if heading:
            level = len(heading.group(1))
            if level == 1:
                if not first_heading:
                    story.append(PageBreak())
                first_heading = False
            story.append(
                Paragraph(
                    inline_markup(heading.group(2)),
                    styles[f"h{level}"],
                )
            )
            index += 1
            continue
        numbered = re.match(r"^(\d+)\.\s+(.+)$", text)
        if numbered:
            story.append(
                Paragraph(
                    f"{numbered.group(1)}. {inline_markup(numbered.group(2))}",
                    styles["list"],
                )
            )
            index += 1
            continue
        if text.startswith("- "):
            story.append(Paragraph(f"• {inline_markup(text[2:])}", styles["list"]))
            index += 1
            continue
        story.append(Paragraph(inline_markup(text), styles["body"]))
        index += 1

    document = ManualDocTemplate(
        str(OUTPUT),
        pagesize=letter,
        leftMargin=2.0 * cm,
        rightMargin=2.0 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title="InkScript 墨剧工坊客户端使用手册",
        author="InkScript 墨剧工坊",
    )
    document.build(story)
    print(OUTPUT)


if __name__ == "__main__":
    build()

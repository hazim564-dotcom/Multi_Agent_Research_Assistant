# backend/pdf.py

import re
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_SAFE_URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def _clean_line(line: str) -> str:
    """Escape user/LLM-generated text for ReportLab's mini-XML markup, then
    re-introduce **bold** as real <b> tags (safe: injected after escaping)."""
    escaped = xml_escape(line)
    return _BOLD_RE.sub(r"<b>\1</b>", escaped)


def render_report_pdf(topic: str, draft: str, sources: list[dict]) -> bytes:
    """Renders a research report + its citations as a downloadable PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()

    story = [Paragraph(xml_escape(topic or "Research Report"), styles["Title"]), Spacer(1, 0.25 * inch)]

    for raw_line in draft.split("\n"):
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 0.1 * inch))
            continue
        if line.startswith("### "):
            story.append(Paragraph(_clean_line(line[4:]), styles["Heading3"]))
        elif line.startswith("## "):
            story.append(Paragraph(_clean_line(line[3:]), styles["Heading2"]))
        elif line.startswith("# "):
            story.append(Paragraph(_clean_line(line[2:]), styles["Heading1"]))
        else:
            story.append(Paragraph(_clean_line(line), styles["BodyText"]))

    if sources:
        story.append(Spacer(1, 0.3 * inch))
        story.append(Paragraph("Sources", styles["Heading2"]))
        items = []
        for s in sources:
            title = xml_escape(s.get("title", "Untitled"))
            url = s.get("url", "")
            source_type = xml_escape(s.get("source_type", "web"))
            if _SAFE_URL_RE.match(url):
                text = f'<link href="{xml_escape(url)}">{title}</link> ({source_type})'
            else:
                text = f"{title} ({source_type})"
            items.append(ListItem(Paragraph(text, styles["BodyText"])))
        story.append(ListFlowable(items, bulletType="bullet"))

    doc.build(story)
    return buffer.getvalue()

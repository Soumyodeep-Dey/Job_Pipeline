"""Create final files only after review. No network calls or claims are generated."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab import rl_config
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer


def kind(index, line):
    if not index:
        return "name"
    if index <= 2 and ("|" in line or "@" in line):
        return "contact"
    if " / " in line:
        return "entry"
    if line.isupper() and len(line) < 48 and "|" not in line and not any(c.isdigit() for c in line):
        return "section"
    return "body"


def export_resume(content):
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.top_margin = section.bottom_margin = Inches(.62)
    section.left_margin = section.right_margin = Inches(.72)
    lines = content.splitlines()
    sizes = {"name": 18, "contact": 9.5, "section": 11.5, "entry": 11, "body": 10.5}
    for index, line in enumerate(lines):
        category = kind(index, line)
        para = document.add_paragraph(style={"name":"Title","section":"Heading 1","entry":"Heading 2"}.get(category,"Normal"))
        fmt = para.paragraph_format
        fmt.keep_with_next = category != "body"
        fmt.space_before = Pt(9 if category in ("section","entry") else 0)
        fmt.space_after, fmt.line_spacing = Pt(4), 1.15
        run = para.add_run(line)
        run.font.name, run.font.size = "Arial", Pt(sizes[category])
        run.bold = category not in ("body", "contact")
        run.font.color.rgb = RGBColor.from_string("164F59" if category == "section" else "192936")
    word = BytesIO()
    document.save(word)
    # ReportLab ships this font; no system fonts or network dependencies needed.
    font_path = next(Path(p) / 'Vera.ttf' for p in rl_config.TTFSearchPath if (Path(p) / 'Vera.ttf').exists())
    if 'ResumeVera' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('ResumeVera', str(font_path)))
    if "ResumeBold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("ResumeBold", str(font_path.with_name("VeraBd.ttf"))))
    styles = {key: ParagraphStyle(key, fontName="ResumeVera" if key in ("body","contact") else "ResumeBold",
              fontSize=size, leading=size+4, spaceAfter=4, spaceBefore=9 if key in ("section","entry") else 0,
              keepWithNext=key!="body", textColor=HexColor("#164F59" if key=="section" else "#192936"))
              for key,size in sizes.items()}
    pdf = BytesIO()
    flow = [Paragraph(escape(line), styles[kind(i,line)]) if line.strip() else Spacer(1, 6)
            for i, line in enumerate(lines)]
    SimpleDocTemplate(pdf, pagesize=A4, leftMargin=46, rightMargin=46, topMargin=38, bottomMargin=38).build(flow)
    return pdf.getvalue(), word.getvalue()


def validate_exports(content, pdf, word):
    """Read both files back. Never approve a missing line or a damaged export."""
    pages = PdfReader(BytesIO(pdf)).pages
    extracted = " ".join(page.extract_text() for page in pages)
    doc_text = " ".join(p.text for p in Document(BytesIO(word)).paragraphs)
    expected = content.split()
    if not expected or extracted.split() != expected or doc_text.split() != expected:
        raise ValueError("Export text differs from the reviewed wording. Check unsupported characters and long links.")
    if len(pages) > 2:
        raise ValueError("PDF exceeds two pages. Shorten the proposal before approving.")
    return len(pages)

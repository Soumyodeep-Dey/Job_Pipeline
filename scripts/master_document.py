"""Build a private, editable Word draft from the curated profile."""
import json
from pathlib import Path
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

MASTER = Path(__file__).resolve().parents[1] / "resume" / "master"


def build():
    profile = json.loads((MASTER / "master_profile.json").read_text(encoding="utf-8-sig"))
    inventory = json.loads((MASTER / "evidence.json").read_text(encoding="utf-8-sig"))
    doc = Document()
    section = doc.sections[0]
    section.page_height, section.page_width = Mm(297), Mm(210)
    section.left_margin = section.right_margin = Mm(17)
    section.top_margin = section.bottom_margin = Mm(18)
    doc.core_properties.author = profile["name"]
    doc.core_properties.title = profile["name"] + " | Master resume"
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    normal.font.color.rgb = RGBColor.from_string("25364B")
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.14

    def run(p, value, size=10.8, color="152F4B", bold=False):
        r = p.add_run(value)
        r.font.name = "Calibri"
        r.bold = bold
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor.from_string(color)

    def heading(text):
        p = doc.add_paragraph(style="Heading 1")
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        run(p, text.upper(), 10.5, "006B67", True)
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for k, v in dict(val="single", sz="6", space="2", color="A5CFCA").items():
            bottom.set(qn("w:" + k), v)
        borders.append(bottom)
        p._p.get_or_add_pPr().append(borders)

    for index, page in enumerate(profile["pages"]):
        p = doc.add_paragraph()
        if index:
            p.paragraph_format.page_break_before = True
            run(p, profile["name"], 14, bold=True)
        else:
            run(p, profile["name"], 26, bold=True)
            for line in profile["contact"]:
                run(doc.add_paragraph(), line, 10, "355267")
        for group in page:
            heading(group["section"])
            for item in group["items"]:
                for source in item["sources"]:
                    if not inventory["files"].get(source, {}).get("hash"):
                        raise ValueError("Review the missing source for " + group["section"] + " — " + source)
                if group.get("compact"):
                    p = doc.add_paragraph()
                    run(p, item["title"] + "   ", bold=True)
                    p.add_run(" ".join(item["lines"]))
                    continue
                if item["title"]:
                    p = doc.add_paragraph()
                    fmt = p.paragraph_format
                    fmt.keep_with_next = True
                    fmt.space_before = Pt(7)
                    fmt.tab_stops.add_tab_stop(Mm(175), WD_TAB_ALIGNMENT.RIGHT)
                    run(p, item["title"], 11.5, bold=True)
                    if item["when"]:
                        run(p, "\t" + item["when"], 10, "33625F", True)
                for text in item["lines"]:
                    doc.add_paragraph(text)
    doc.save(MASTER / "Master_Resume.docx")


if __name__ == "__main__":
    build()

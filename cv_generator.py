"""Generate a clean, ATS-friendly DOCX CV from tuned CV data."""

import os
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _set_font(run, name="Calibri", size=11, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def _add_heading(doc: Document, text: str, level: int = 1):
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(10)
    para.paragraph_format.space_after = Pt(2)
    run = para.add_run(text.upper())
    _set_font(run, size=10, bold=True, color=(31, 73, 125))  # dark blue
    # Bottom border
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "1F497D")
    pBdr.append(bottom)
    para._p.get_or_add_pPr().append(pBdr)
    return para


def _add_bullet(doc: Document, text: str):
    para = doc.add_paragraph(style="List Bullet")
    para.paragraph_format.space_before = Pt(1)
    para.paragraph_format.space_after = Pt(1)
    para.paragraph_format.left_indent = Inches(0.2)
    run = para.add_run(text)
    _set_font(run, size=10)
    return para


def _add_normal(doc: Document, text: str, bold=False, size=10):
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(1)
    para.paragraph_format.space_after = Pt(1)
    run = para.add_run(text)
    _set_font(run, size=size, bold=bold)
    return para


def generate_docx(tuned: dict, profile: dict, output_path: str) -> str:
    """Generate a DOCX CV and return the file path."""
    doc = Document()

    # Margins
    for section in doc.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # === HEADER ===
    name_para = doc.add_paragraph()
    name_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name_para.add_run(profile.get("name", "").upper())
    _set_font(name_run, size=16, bold=True, color=(31, 73, 125))

    contact_parts = []
    if profile.get("location"):
        contact_parts.append(profile["location"])
    contact_para = doc.add_paragraph()
    contact_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_run = contact_para.add_run(" | ".join(contact_parts) if contact_parts else "")
    _set_font(contact_run, size=10, color=(89, 89, 89))

    doc.add_paragraph()

    # === PROFESSIONAL SUMMARY ===
    _add_heading(doc, "Professional Summary")
    summary_para = doc.add_paragraph()
    summary_para.paragraph_format.space_before = Pt(4)
    summary_run = summary_para.add_run(tuned.get("summary", ""))
    _set_font(summary_run, size=10)

    # === SKILLS ===
    _add_heading(doc, "Core Skills")
    skills = tuned.get("skills", {})
    if skills.get("technical"):
        tech_para = doc.add_paragraph()
        tech_para.paragraph_format.space_before = Pt(2)
        label = tech_para.add_run("Technical:  ")
        _set_font(label, size=10, bold=True)
        vals = tech_para.add_run(", ".join(skills["technical"]))
        _set_font(vals, size=10)
    if skills.get("tools"):
        tools_para = doc.add_paragraph()
        tools_para.paragraph_format.space_before = Pt(2)
        label = tools_para.add_run("Tools:  ")
        _set_font(label, size=10, bold=True)
        vals = tools_para.add_run(", ".join(skills["tools"]))
        _set_font(vals, size=10)
    if skills.get("soft"):
        soft_para = doc.add_paragraph()
        soft_para.paragraph_format.space_before = Pt(2)
        label = soft_para.add_run("Leadership & Soft:  ")
        _set_font(label, size=10, bold=True)
        vals = soft_para.add_run(", ".join(skills["soft"]))
        _set_font(vals, size=10)

    # === EXPERIENCE ===
    _add_heading(doc, "Work Experience")
    for exp in tuned.get("experience", []):
        title_para = doc.add_paragraph()
        title_para.paragraph_format.space_before = Pt(6)
        title_run = title_para.add_run(exp.get("title", ""))
        _set_font(title_run, size=11, bold=True)
        company_run = title_para.add_run(f"  |  {exp.get('company', '')}  |  {exp.get('duration', '')}")
        _set_font(company_run, size=10, color=(89, 89, 89))

        for bullet in exp.get("bullets", []):
            _add_bullet(doc, bullet)

    # === EDUCATION ===
    _add_heading(doc, "Education")
    for edu in tuned.get("education", []):
        edu_para = doc.add_paragraph()
        edu_para.paragraph_format.space_before = Pt(4)
        degree_run = edu_para.add_run(f"{edu.get('degree', '')} — {edu.get('field', '')}".strip(" —"))
        _set_font(degree_run, size=10, bold=True)
        inst_run = edu_para.add_run(f"\n{edu.get('institution', '')}  |  {edu.get('year', '')}")
        _set_font(inst_run, size=10, color=(89, 89, 89))

    # === CERTIFICATIONS ===
    certs = tuned.get("certifications", [])
    if certs:
        _add_heading(doc, "Certifications")
        for cert in certs:
            _add_bullet(doc, cert)

    # === ATS NOTE (hidden section for reference) ===
    doc.add_paragraph()
    note_para = doc.add_paragraph()
    note_run = note_para.add_run(f"[Tuned for: {tuned.get('job', {}).get('title', '')} at {tuned.get('job', {}).get('company', '')} | ATS score: {tuned.get('keyword_coverage_score', '')}%]")
    _set_font(note_run, size=8, color=(200, 200, 200))

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    doc.save(output_path)
    return output_path

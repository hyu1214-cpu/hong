"""
report.py
책무구조도 이행현황 보고서 Word 파일 생성
"""

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from datetime import datetime


def _set_cell_bg(cell, hex_color: str):
    """셀 배경색 설정"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def generate_word_report(
    draft: dict,
    period: str,
    division_name: str,
    executive_name: str,
    output_path: str
) -> str:
    """
    보고서 초안 Word 파일 생성

    Args:
        draft: {"점검활동": "...", "조치활동": "...", "보고활동": "..."}
        period: "2025년 3월"
        division_name: "여신심사부"
        executive_name: "홍길동 전무"
        output_path: 저장 경로
    """
    doc = Document()

    # ── 페이지 여백 ──
    for section in doc.sections:
        section.top_margin    = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin   = Cm(3.0)
        section.right_margin  = Cm(2.5)

    # ── 제목 ──
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(f"책무구조도 이행현황 보고서")
    run.font.size = Pt(16)
    run.font.bold = True
    run.font.color.rgb = RGBColor(0x1A, 0x3A, 0x5C)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.add_run(f"{period} | {division_name} | 보고 대상: {executive_name}").font.size = Pt(10)

    doc.add_paragraph()

    # ── 기본 정보 테이블 ──
    info_table = doc.add_table(rows=2, cols=4)
    info_table.style = "Table Grid"
    headers = ["대상 기간", "부서명", "보고 대상 임원", "작성일"]
    values  = [period, division_name, executive_name, datetime.today().strftime("%Y.%m.%d")]
    for i, (h, v) in enumerate(zip(headers, values)):
        hcell = info_table.cell(0, i)
        hcell.text = h
        hcell.paragraphs[0].runs[0].font.bold = True
        hcell.paragraphs[0].runs[0].font.size = Pt(9)
        _set_cell_bg(hcell, "1A3A5C")
        hcell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        vcell = info_table.cell(1, i)
        vcell.text = v
        vcell.paragraphs[0].runs[0].font.size = Pt(9)

    doc.add_paragraph()

    # ── 3대 활동 섹션 ──
    categories = [
        ("점검활동", "기준 마련·집행·준수 점검", "E6F1FB", "0C447C"),
        ("조치활동", "위반·교육훈련·제재 요구",   "E1F5EE", "085041"),
        ("보고활동", "대표이사 앞 보고",           "EEEDFE", "3C3489"),
    ]

    for cat_name, cat_desc, bg_color, text_color in categories:
        # 섹션 헤더
        hdr = doc.add_paragraph()
        hdr_run = hdr.add_run(f"■ {cat_name}  |  {cat_desc}")
        hdr_run.font.bold = True
        hdr_run.font.size = Pt(11)
        r, g, b = int(text_color[:2], 16), int(text_color[2:4], 16), int(text_color[4:], 16)
        hdr_run.font.color.rgb = RGBColor(r, g, b)

        # 본문
        body_text = draft.get(cat_name, "해당 사항 없음.")
        body = doc.add_paragraph()
        body.paragraph_format.left_indent = Cm(0.5)
        body_run = body.add_run(body_text)
        body_run.font.size = Pt(10)

        doc.add_paragraph()

    # ── 서명란 ──
    doc.add_paragraph()
    sig_para = doc.add_paragraph()
    sig_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sig_run = sig_para.add_run(f"작성자: {'_' * 15}   확인: {executive_name}  {'_' * 10}")
    sig_run.font.size = Pt(9)
    sig_run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.save(output_path)
    return output_path

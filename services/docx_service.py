"""Word(.docx) 회의 결과 보고서 템플릿의 {{ }} 자리표시자를 실제 값으로 채우는 모듈."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import Iterator, Optional

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "meeting_report_template.docx"

# 템플릿 안의 {{key}} 형태 자리표시자
PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _iter_block_paragraphs(parent) -> Iterator[Paragraph]:
    """문서 본문과 표(중첩 표 포함) 안에 있는 모든 문단을 순회합니다."""
    for paragraph in parent.paragraphs:
        yield paragraph
    for table in getattr(parent, "tables", []):
        for row in table.rows:
            for cell in row.cells:
                yield from _iter_block_paragraphs(cell)


def _set_run_text(run: Run, text: str) -> None:
    """run의 텍스트를 교체합니다. 줄바꿈(\\n)은 <w:br/>로 표현되어 같은 서식을 유지합니다."""
    for child in list(run._r):
        if child.tag in (qn("w:t"), qn("w:br"), qn("w:tab")):
            run._r.remove(child)

    lines = text.split("\n") if text else [""]
    for index, line in enumerate(lines):
        if index > 0:
            run._r.append(OxmlElement("w:br"))
        t = OxmlElement("w:t")
        t.set(qn("xml:space"), "preserve")
        t.text = line
        run._r.append(t)


def _replace_in_paragraph(paragraph: Paragraph, data: dict) -> None:
    # 일반적인 경우: 하나의 run 안에 자리표시자 전체가 들어있음
    for run in paragraph.runs:
        match = PLACEHOLDER_PATTERN.fullmatch(run.text.strip())
        if match:
            key = match.group(1)
            _set_run_text(run, data.get(key, "") or "")

    # 예외적인 경우: 자리표시자가 여러 run으로 나뉘어 있을 때를 대비한 안전장치
    if PLACEHOLDER_PATTERN.search(paragraph.text) and paragraph.runs:
        full_text = paragraph.text

        def _replace(m: re.Match) -> str:
            return data.get(m.group(1), "") or ""

        new_text = PLACEHOLDER_PATTERN.sub(_replace, full_text)
        first_run, *rest_runs = paragraph.runs
        _set_run_text(first_run, new_text)
        for extra_run in rest_runs:
            _set_run_text(extra_run, "")


def fill_template(data: dict, template_path: Optional[Path] = None) -> bytes:
    """{{key}} 자리표시자를 data의 값으로 채운 docx 파일을 바이트로 반환합니다."""
    path = template_path or TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"템플릿 파일을 찾을 수 없습니다: {path}")

    document = Document(str(path))

    for paragraph in _iter_block_paragraphs(document):
        _replace_in_paragraph(paragraph, data)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()

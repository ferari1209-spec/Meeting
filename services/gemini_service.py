"""Gemini API를 호출해 회의 메모를 회의 결과 보고서 형식(dict)으로 정리하는 모듈."""

from __future__ import annotations

import datetime
import json
from typing import Optional

from google import genai
from google.genai import types

DEFAULT_MODEL = "gemini-2.5-flash"

# Word 템플릿의 {{key}} 자리표시자와 1:1로 대응하는 최종 필드들
FIELD_KEYS = [
    "date",
    "location",
    "attendees",
    "reporter",
    "title",
    "agenda",
    "content",
    "tasks",
    "references",
]

# JSON 문자열 안에 직접 개행(\n)을 넣도록 모델에게 맡기면 잘 지켜지지 않는 경우가 많아,
# "소제목 + 항목 목록", "담당자 + 업무 목록" 같은 배열/구조로 받은 뒤
# 파이썬에서 "■ / - / 빈 줄" 형식으로 직접 조립합니다.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "date": {"type": "string", "description": "회의 일시"},
        "location": {"type": "string", "description": "회의 장소"},
        "attendees": {"type": "string", "description": "참석자 (쉼표로 구분)"},
        "reporter": {"type": "string", "description": "보고자"},
        "title": {"type": "string", "description": "회의명"},
        "agenda": {"type": "string", "description": "회의 안건"},
        "content_sections": {
            "type": "array",
            "description": "회의 내용을 성격이 비슷한 주제끼리 묶은 2~3개의 소제목 목록",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {
                        "type": "string",
                        "description": "소제목 텍스트 ('■' 기호는 포함하지 않음)",
                    },
                    "bullets": {
                        "type": "array",
                        "description": "이 소제목에 속하는 개조식 문장 목록 ('-' 기호는 포함하지 않음)",
                        "items": {"type": "string"},
                    },
                },
                "required": ["heading", "bullets"],
            },
        },
        "task_groups": {
            "type": "array",
            "description": "향후 업무 계획을 담당자별로 묶은 목록",
            "items": {
                "type": "object",
                "properties": {
                    "owner": {
                        "type": "string",
                        "description": (
                            "담당자 이름(또는 직책). 담당자가 명확하지 않으면 회의를 주도했거나 그 업무를 "
                            "요청한 사람의 실제 이름/직책 뒤에 '/전체'를 붙여 표기 (예: 김팀장/전체)"
                        ),
                    },
                    "items": {
                        "type": "array",
                        "description": "이 담당자가 처리할 업무 목록",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {
                                    "type": "string",
                                    "description": "업무 내용 (개조식 문장, 마감일 텍스트는 제외)",
                                },
                                "deadline": {
                                    "type": "string",
                                    "description": "마감일. 언급이 없으면 빈 문자열",
                                },
                            },
                            "required": ["text", "deadline"],
                        },
                    },
                },
                "required": ["owner", "items"],
            },
        },
        "references": {"type": "string", "description": "참고 자료. 없으면 정확히 '없음'"},
    },
    "required": [
        "date",
        "location",
        "attendees",
        "reporter",
        "title",
        "agenda",
        "content_sections",
        "task_groups",
        "references",
    ],
}


class MeetingMinutesError(RuntimeError):
    """회의록 생성 과정에서 발생한 오류."""


def _build_prompt(memo: str, today_str: str) -> str:
    return f"""당신은 기업의 회의 결과 보고서를 작성하는 전문 비서입니다.
아래 [회의 메모]는 회의 중 나온 대화를 그대로 받아적은 내용입니다.
이 메모를 바탕으로 회의 결과 보고서의 각 항목을 아래 규칙에 맞춰 작성하세요.

# 공통 규칙
- 대화체 표현을 그대로 옮기지 말고, 공식 보고서에 쓰는 개조식(명사형 종결) 문장으로 정리합니다.
  예) "다음 주까지 하기로 했어요" -> "다음 주까지 진행 예정"
- 회의에서 나온 주요 논의 내용과 결정사항이 하나도 빠지지 않도록 반영합니다.
- 이모지, 불필요한 수식어, 존댓말 어미는 사용하지 않습니다.

# content_sections (회의 내용) 작성 규칙
- 메모 내용을 성격이 비슷한 주제끼리 묶어 2~3개의 소제목(heading)으로 나눕니다.
- 각 소제목의 bullets에는 짧은 개조식 문장을 항목별로 하나씩 나눠 담습니다.
- heading에는 "■"를 붙이지 말고, bullets 각 항목에는 "-"를 붙이지 마세요. (화면 표시 시 자동으로 붙습니다)

# task_groups (향후 업무 계획) 작성 규칙
- "반영", "확정", "정리"처럼 실행 의미가 담긴 문장(회의 후 누군가 실제로 처리해야 하는 업무)을 빠짐없이 모두 포함합니다.
- 담당자별로 그룹(owner)을 묶고, 그 담당자가 처리할 업무를 items에 나열합니다.
- 담당자를 명확히 특정할 수 없으면, 회의를 주도했거나 그 업무를 요청/지시한 실제 사람의 이름(또는 직책) 뒤에
  "/전체"를 붙여 표기합니다. (예: 요청자가 "김팀장"이라면 owner는 "김팀장/전체")
- owner에는 실제 이름·직책만 쓰고, "이름" "역할" 같은 설명 단어 자체를 그대로 쓰지 마세요.
- 마감일이 언급된 업무는 deadline 필드에 마감일 텍스트만 담고, 없으면 빈 문자열로 둡니다. (item text에는 마감일을 포함하지 마세요)

# 그 외 필드 작성 규칙
- date(일시): 메모에 날짜/시간이 명시돼 있으면 그대로 사용합니다. "오늘"처럼 특정 날짜가 없으면 실제 오늘 날짜인 "{today_str}"를 사용합니다.
- location(회의 장소), attendees(참석자), reporter(보고자), title(회의명), agenda(회의 안건)은 메모에서 알 수 있는 내용을 바탕으로 간결히 작성하고, 전혀 언급이 없으면 "미정"으로 표기합니다.
- references(참고 자료): 메모에 언급된 자료가 있으면 정리하고, 없으면 정확히 "없음"이라고만 씁니다.

# 출력
반드시 지정된 JSON 스키마 형식으로만 응답하세요. 다른 설명은 추가하지 마세요.

[회의 메모]
{memo}
"""


def _format_content(content_sections: list) -> str:
    blocks = []
    for section in content_sections or []:
        heading = (section.get("heading") or "").strip()
        bullets = [b.strip() for b in (section.get("bullets") or []) if str(b).strip()]
        lines = [f"■ {heading}"] if heading else []
        lines.extend(f"- {bullet}" for bullet in bullets)
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _format_tasks(task_groups: list) -> str:
    blocks = []
    for group in task_groups or []:
        owner = (group.get("owner") or "").strip()
        lines = [owner] if owner else []
        for item in group.get("items") or []:
            text = (item.get("text") or "").strip()
            deadline = (item.get("deadline") or "").strip()
            if not text:
                continue
            line = f"- {text}"
            if deadline:
                line += f" (마감: {deadline})"
            lines.append(line)
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def generate_minutes(
    memo: str,
    api_key: str,
    model_name: str = DEFAULT_MODEL,
    today: Optional[datetime.date] = None,
) -> dict:
    """회의 메모를 Gemini에게 보내 회의 결과 보고서 항목(dict)으로 정리해 돌려줍니다."""
    if not memo or not memo.strip():
        raise MeetingMinutesError("회의 메모 내용이 비어 있습니다.")
    if not api_key:
        raise MeetingMinutesError(
            "Gemini API 키가 설정되어 있지 않습니다. .streamlit/secrets.toml의 GEMINI_API_KEY를 확인하세요."
        )

    today_str = (today or datetime.date.today()).strftime("%Y년 %m월 %d일")
    prompt = _build_prompt(memo, today_str)

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RESPONSE_SCHEMA,
                temperature=0.3,
            ),
        )
    except Exception as exc:  # noqa: BLE001 - 사용자에게 원인을 그대로 전달
        raise MeetingMinutesError(f"Gemini API 호출에 실패했습니다: {exc}") from exc

    raw_text = getattr(response, "text", None)
    if not raw_text:
        raise MeetingMinutesError("Gemini 응답에서 텍스트를 찾을 수 없습니다.")

    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise MeetingMinutesError(f"Gemini 응답을 JSON으로 해석할 수 없습니다: {exc}") from exc

    def _text(key: str) -> str:
        value = raw.get(key)
        return value if isinstance(value, str) else ("" if value is None else str(value))

    data = {
        "date": _text("date"),
        "location": _text("location"),
        "attendees": _text("attendees"),
        "reporter": _text("reporter"),
        "title": _text("title"),
        "agenda": _text("agenda"),
        "content": _format_content(raw.get("content_sections") or []),
        "tasks": _format_tasks(raw.get("task_groups") or []),
        "references": _text("references"),
    }

    return data

"""회의 메모를 입력하면 Gemini가 정리하고, Word 회의 결과 보고서(docx)로 내려받는 Streamlit 앱."""

from __future__ import annotations

import datetime
import re

import streamlit as st

from services.docx_service import fill_template
from services.gemini_service import DEFAULT_MODEL, FIELD_KEYS, MeetingMinutesError, generate_minutes

st.set_page_config(page_title="회의 결과 보고서 자동 생성기", page_icon="📝", layout="wide")

# 입력 항목 이름(일시/회의 장소 등)이 입력값과 뚜렷이 구분되도록 굵게 표시
st.markdown(
    """
    <style>
    div[data-testid="stWidgetLabel"] p {
        font-weight: 700;
        font-size: 1.05rem;
        color: #111827;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

FIELD_LABELS = {
    "date": "일시",
    "location": "회의 장소",
    "attendees": "참석자",
    "reporter": "보고자",
    "title": "회의명",
    "agenda": "회의 안건",
    "content": "회의 내용",
    "tasks": "향후 업무 계획",
    "references": "참고 자료",
}

SAMPLE_MEMO = """(예시)
김팀장: 오늘 회의는 3분기 마케팅 캠페인 관련해서 진행할게요.
이과장: 지난주 논의했던 SNS 광고 예산은 500만원으로 확정하면 될 것 같아요.
김팀장: 좋습니다. 그럼 그렇게 확정하고, 박대리가 이번주 금요일까지 광고 대행사에 전달해주세요.
박대리: 네, 알겠습니다.
이과장: 그리고 신제품 런칭 일정은 다음달 15일로 잡혔는데, 홈페이지 배너 디자인은 최디자이너가 맡아서 다음주 수요일까지 시안 3개 정리해서 공유해주시면 좋겠습니다.
최디자이너: 네, 진행하겠습니다.
김팀장: 참고로 지난 캠페인 결과 리포트는 별도로 공유된 게 없으니 이번엔 꼭 정리해서 전체 공유 부탁드려요.
"""


def _get_secret(key: str, default: str = "") -> str:
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def _sanitize_filename(name: str) -> str:
    name = name.strip() or "회의결과보고서"
    return re.sub(r'[\\/:*?"<>|\n\r]+', "_", name)


def _init_state() -> None:
    if "minutes" not in st.session_state:
        st.session_state.minutes = {key: "" for key in FIELD_KEYS}
    if "generated" not in st.session_state:
        st.session_state.generated = False
    if "memo" not in st.session_state:
        st.session_state.memo = ""


_init_state()

st.title("📝 회의 결과 보고서 자동 생성기")
st.caption("회의 메모를 입력하면 Gemini가 회의록 형식으로 정리하고, Word(.docx) 파일로 내려받을 수 있습니다.")

api_key = _get_secret("GEMINI_API_KEY")
model_name = _get_secret("GEMINI_MODEL", DEFAULT_MODEL)

with st.sidebar:
    st.subheader("설정")
    if api_key:
        st.success("Gemini API 키가 설정되어 있습니다.")
    else:
        st.error("Gemini API 키가 없습니다.")
        st.caption(
            "`.streamlit/secrets.toml` 파일에 아래와 같이 추가하세요.\n\n"
            "```toml\nGEMINI_API_KEY = \"발급받은 API 키\"\n```"
        )
    st.caption(f"사용 모델: `{model_name}`")
    st.divider()
    st.caption("오늘 날짜: " + datetime.date.today().strftime("%Y년 %m월 %d일"))

st.markdown("### ① 회의 메모 입력")
memo = st.text_area(
    "회의에서 나온 대화 내용을 그대로 붙여넣으세요.",
    height=260,
    placeholder=SAMPLE_MEMO,
    key="memo",
)

generate_col, _ = st.columns([1, 4])
with generate_col:
    generate_clicked = st.button("✨ AI로 회의록 정리하기", type="primary", use_container_width=True)

if generate_clicked:
    if not api_key:
        st.error("Gemini API 키가 설정되어 있지 않습니다. 사이드바 안내를 확인하세요.")
    elif not memo.strip():
        st.warning("회의 메모를 먼저 입력해주세요.")
    else:
        with st.spinner("Gemini가 회의 내용을 정리하는 중입니다..."):
            try:
                minutes = generate_minutes(memo, api_key=api_key, model_name=model_name)
                st.session_state.minutes = minutes
                st.session_state.generated = True
                st.success("회의록 정리가 완료되었습니다. 아래에서 내용을 확인하고 수정하세요.")
            except MeetingMinutesError as exc:
                st.error(str(exc))

if st.session_state.generated:
    st.markdown("### ② 정리된 내용 확인 및 수정")
    st.caption("아래 내용을 직접 수정할 수 있습니다. 수정이 끝나면 Word 파일을 생성하세요.")

    minutes = st.session_state.minutes

    col1, col2 = st.columns(2)
    with col1:
        minutes["date"] = st.text_input(FIELD_LABELS["date"], value=minutes.get("date", ""))
        minutes["attendees"] = st.text_input(FIELD_LABELS["attendees"], value=minutes.get("attendees", ""))
    with col2:
        minutes["location"] = st.text_input(FIELD_LABELS["location"], value=minutes.get("location", ""))
        minutes["reporter"] = st.text_input(FIELD_LABELS["reporter"], value=minutes.get("reporter", ""))

    minutes["title"] = st.text_input(FIELD_LABELS["title"], value=minutes.get("title", ""))
    minutes["agenda"] = st.text_area(FIELD_LABELS["agenda"], value=minutes.get("agenda", ""), height=80)

    minutes["content"] = st.text_area(
        FIELD_LABELS["content"],
        value=minutes.get("content", ""),
        height=280,
        help='소제목은 "■ "로 시작, 세부 내용은 "- "로 시작, 소제목 사이는 빈 줄로 구분합니다.',
    )
    minutes["tasks"] = st.text_area(
        FIELD_LABELS["tasks"],
        value=minutes.get("tasks", ""),
        height=200,
        help="담당자별로 묶어서 작성하고, 마감일이 있으면 (마감: OO) 형태로 표기합니다.",
    )
    minutes["references"] = st.text_area(
        FIELD_LABELS["references"], value=minutes.get("references", ""), height=68
    )

    st.session_state.minutes = minutes

    st.markdown("### ③ Word 파일 다운로드")
    build_col, _ = st.columns([1, 4])
    with build_col:
        build_clicked = st.button("📄 Word 파일 생성", use_container_width=True)

    if build_clicked:
        try:
            docx_bytes = fill_template(st.session_state.minutes)
            file_title = st.session_state.minutes.get("title") or "회의결과보고서"
            file_name = f"{_sanitize_filename(file_title)}.docx"
            st.session_state["docx_bytes"] = docx_bytes
            st.session_state["docx_file_name"] = file_name
            st.success("Word 파일이 생성되었습니다. 아래 버튼으로 내려받으세요.")
        except Exception as exc:  # noqa: BLE001
            st.error(f"Word 파일 생성 중 오류가 발생했습니다: {exc}")

    if st.session_state.get("docx_bytes"):
        st.download_button(
            "⬇️ 회의 결과 보고서 다운로드 (.docx)",
            data=st.session_state["docx_bytes"],
            file_name=st.session_state.get("docx_file_name", "회의결과보고서.docx"),
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )

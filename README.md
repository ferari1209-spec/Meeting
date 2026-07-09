# 회의 결과 보고서 자동 생성기

회의 메모(대화 내용)를 입력하면 Gemini가 회의록 형식으로 정리해주고, 정리된 내용을 검토·수정한 뒤 Word(.docx) 회의 결과 보고서로 내려받을 수 있는 Streamlit 앱입니다.

## 폴더 구조

```
.
├── app.py                          # Streamlit 메인 앱
├── services/
│   ├── gemini_service.py           # Gemini API 호출 및 JSON 구조화
│   └── docx_service.py             # Word 템플릿의 {{ }} 채우기
├── templates/
│   └── meeting_report_template.docx  # 회의 결과 보고서 Word 템플릿
├── .streamlit/
│   └── secrets.toml.example        # secrets.toml 작성용 예시 (실제 키는 미포함)
├── requirements.txt
└── .gitignore
```

## 준비하기

1. Python 3.10 이상을 설치합니다.
2. 가상환경을 만들고 패키지를 설치합니다.

   ```bash
   python -m venv .venv
   .venv\Scripts\activate      # Windows
   pip install -r requirements.txt
   ```

3. Gemini API 키를 발급받습니다. ([Google AI Studio](https://aistudio.google.com/apikey))
4. `.streamlit/secrets.toml.example` 파일을 복사해 같은 폴더에 `secrets.toml`로 저장하고, 발급받은 키를 입력합니다.

   ```toml
   GEMINI_API_KEY = "발급받은 Gemini API 키"
   ```

   `secrets.toml`은 `.gitignore`에 등록되어 있어 git에 커밋되지 않습니다.

## 실행하기

```bash
streamlit run app.py
```

브라우저가 열리면:

1. 회의 메모(대화 내용)를 그대로 붙여넣습니다.
2. **AI로 회의록 정리하기** 버튼을 눌러 Gemini가 정리한 내용을 확인합니다.
3. 화면에서 내용을 직접 수정합니다.
4. **Word 파일 생성** → **다운로드** 버튼을 눌러 완성된 회의 결과 보고서(.docx)를 내려받습니다.

## 참고

- Word 템플릿의 자리표시자: `{{date}}`, `{{location}}`, `{{attendees}}`, `{{reporter}}`, `{{title}}`, `{{agenda}}`, `{{content}}`, `{{tasks}}`, `{{references}}`
- 템플릿 파일(`templates/meeting_report_template.docx`)의 자리표시자 이름을 바꾸면 `services/gemini_service.py`의 `RESPONSE_SCHEMA`도 함께 수정해야 합니다.

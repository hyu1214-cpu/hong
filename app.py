"""
app.py
책무구조도 이행현황 보고서 자동화 도구
실행: streamlit run app.py
"""

import streamlit as st
import pandas as pd
import pdfplumber
import json
import os
import io
import tempfile
from datetime import datetime

# 로컬 모듈
from llm import classify_by_title, classify_by_content, generate_report_draft
from report import generate_word_report

# ─────────────────────────────────────────────
# 페이지 설정
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="책무구조도 보고서 자동화",
    page_icon="📋",
    layout="wide"
)

st.markdown("""
<style>
    .stage-badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: 600;
        margin-right: 6px;
    }
    .s1 { background: #E6F1FB; color: #0C447C; }
    .s2 { background: #E1F5EE; color: #085041; }
    .s3 { background: #EEEDFE; color: #3C3489; }
    .needs-review { background: #FAEEDA; color: #854F0B; }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# 사이드바 설정
# ─────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ 기본 설정")
    api_key = st.text_input("Anthropic API Key", type="password",
                             help="sk-ant-... 형식의 키를 입력하세요")
    if api_key:
        os.environ["ANTHROPIC_API_KEY"] = api_key

    st.divider()
    period       = st.text_input("대상 기간", value=datetime.today().strftime("%Y년 %m월"))
    division     = st.text_input("부서명", value="")
    executive    = st.text_input("보고 대상 임원", value="")

    st.divider()
    st.markdown("**진행 단계**")
    stage = st.session_state.get("stage", 1)
    for i, label in enumerate(["1단계: 목록 업로드·분류", "2단계: PDF 검증", "3단계: 확인·보고서 생성"], 1):
        color = "🔵" if i == stage else ("✅" if i < stage else "⚪")
        st.markdown(f"{color} {label}")

# ─────────────────────────────────────────────
# 세션 상태 초기화
# ─────────────────────────────────────────────
if "stage"          not in st.session_state: st.session_state.stage = 1
if "stage1_results" not in st.session_state: st.session_state.stage1_results = []
if "stage2_results" not in st.session_state: st.session_state.stage2_results = []

# ─────────────────────────────────────────────
# 헤더
# ─────────────────────────────────────────────
st.title("📋 책무구조도 이행현황 보고서 자동화")
st.caption(f"발신문서·품의서 → LLM 분류 → 보고서 초안 자동 생성 | {period}")
st.divider()

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 1단계: 엑셀 업로드 → 제목 기반 분류
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
st.markdown('<span class="stage-badge s1">1단계</span> **발신문서·품의서 목록 업로드 및 1차 분류**', unsafe_allow_html=True)

with st.expander("엑셀 컬럼 형식 안내", expanded=False):
    st.markdown("""
    | 컬럼명 | 설명 | 필수 여부 |
    |--------|------|-----------|
    | `title` 또는 `문서명` | 문서 제목 | ✅ 필수 |
    | `date` 또는 `일자` | 문서 일자 | 권장 |
    | `doc_type` 또는 `문서유형` | 발신문서/품의서 구분 | 권장 |

    컬럼명이 다를 경우 업로드 후 직접 매핑할 수 있습니다.
    """)

uploaded_excel = st.file_uploader("발신문서·품의서 목록 엑셀 (.xlsx)", type=["xlsx", "xls"])

if uploaded_excel:
    df_raw = pd.read_excel(uploaded_excel)
    st.markdown(f"**{len(df_raw)}건** 인식됨")
    st.dataframe(df_raw.head(5), use_container_width=True)

    # 컬럼 매핑
    cols = df_raw.columns.tolist()
    col1, col2, col3 = st.columns(3)
    with col1:
        title_col = st.selectbox("문서 제목 컬럼", options=cols,
                                  index=next((i for i, c in enumerate(cols) if "title" in c.lower() or "문서명" in c or "제목" in c), 0))
    with col2:
        date_col  = st.selectbox("일자 컬럼 (없으면 무시)", options=["(없음)"] + cols)
    with col3:
        type_col  = st.selectbox("문서유형 컬럼 (없으면 무시)", options=["(없음)"] + cols)

    if st.button("▶ 1차 분류 실행 (제목 기반)", type="primary"):
        if not api_key:
            st.error("사이드바에 Anthropic API Key를 입력해주세요.")
        else:
            docs = []
            for _, row in df_raw.iterrows():
                docs.append({
                    "title":    str(row[title_col]),
                    "date":     str(row[date_col])   if date_col  != "(없음)" else "",
                    "doc_type": str(row[type_col])   if type_col  != "(없음)" else "",
                })

            progress = st.progress(0, text="분류 중...")
            results = []
            for i, doc in enumerate(docs):
                from llm import classify_by_title
                try:
                    res = classify_by_title(doc["title"], doc["date"], doc["doc_type"])
                    doc.update(res)
                    doc["needs_review"] = (
                        res.get("confidence") == "low" or
                        (res.get("relevant") and res.get("confidence") == "medium")
                    )
                except Exception as e:
                    doc.update({"relevant": None, "category": None,
                                "confidence": "error", "reason": str(e), "needs_review": True})
                results.append(doc)
                progress.progress((i + 1) / len(docs), text=f"분류 중... {i+1}/{len(docs)}")

            st.session_state.stage1_results = results
            st.session_state.stage = 2
            st.rerun()

# 1단계 결과 표시
if st.session_state.stage1_results:
    results = st.session_state.stage1_results
    relevant = [r for r in results if r.get("relevant")]
    review   = [r for r in relevant if r.get("needs_review")]

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("전체 문서", f"{len(results)}건")
    col2.metric("관련 문서 선별", f"{len(relevant)}건")
    col3.metric("검토 필요", f"{len(review)}건")
    col4.metric("자동 확정", f"{len(relevant) - len(review)}건")

    df_result = pd.DataFrame([
        {
            "문서명": r["title"],
            "일자": r.get("date", ""),
            "관련여부": "✅" if r.get("relevant") else "❌",
            "분류": r.get("category") or "-",
            "신뢰도": r.get("confidence", ""),
            "근거": r.get("reason", ""),
            "검토필요": "⚠️" if r.get("needs_review") else "",
        }
        for r in results
    ])
    st.dataframe(df_result, use_container_width=True, height=300)

st.divider()

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 2단계: PDF 업로드 → 본문 기반 재분류
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
st.markdown('<span class="stage-badge s2">2단계</span> **선별 문서 PDF 업로드 및 본문 기반 검증**', unsafe_allow_html=True)

if not st.session_state.stage1_results:
    st.info("1단계를 먼저 완료해주세요.")
else:
    relevant_docs = [r for r in st.session_state.stage1_results if r.get("relevant")]
    st.caption(f"1단계에서 선별된 **{len(relevant_docs)}건**의 PDF를 업로드해주세요. 파일명이 문서 제목과 일치하지 않아도 됩니다.")

    uploaded_pdfs = st.file_uploader(
        "선별 문서 PDF 업로드 (복수 선택 가능)",
        type=["pdf"],
        accept_multiple_files=True
    )

    if uploaded_pdfs:
        st.markdown(f"**{len(uploaded_pdfs)}개** PDF 업로드됨")

        # PDF ↔ 문서 매핑 UI
        st.markdown("##### PDF와 문서 매핑")
        st.caption("각 PDF가 어떤 문서인지 선택해주세요.")

        doc_titles = ["(매핑 안 함)"] + [r["title"] for r in relevant_docs]
        mapping = {}  # pdf_name → doc index
        for pdf_file in uploaded_pdfs:
            col1, col2 = st.columns([1, 2])
            with col1:
                st.text(pdf_file.name[:30] + "..." if len(pdf_file.name) > 30 else pdf_file.name)
            with col2:
                selected = st.selectbox(f"", doc_titles, key=f"map_{pdf_file.name}", label_visibility="collapsed")
                if selected != "(매핑 안 함)":
                    mapping[pdf_file.name] = selected

        if st.button("▶ 2차 본문 검증 실행", type="primary"):
            if not api_key:
                st.error("API Key를 입력해주세요.")
            else:
                # PDF 텍스트 추출
                pdf_texts = {}
                for pdf_file in uploaded_pdfs:
                    if pdf_file.name in mapping:
                        with pdfplumber.open(io.BytesIO(pdf_file.read())) as pdf:
                            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
                        pdf_texts[mapping[pdf_file.name]] = text

                # 1단계 결과 복사 후 PDF 있는 건만 재분류
                stage2 = []
                progress2 = st.progress(0, text="PDF 검증 중...")
                for i, doc in enumerate(relevant_docs):
                    doc2 = doc.copy()
                    title = doc["title"]
                    if title in pdf_texts:
                        try:
                            res = classify_by_content(title, pdf_texts[title], doc)
                            doc2.update(res)
                            doc2["stage2_done"] = True
                            doc2["needs_review"] = False
                        except Exception as e:
                            doc2["stage2_error"] = str(e)
                    stage2.append(doc2)
                    progress2.progress((i + 1) / len(relevant_docs))

                st.session_state.stage2_results = stage2
                st.session_state.stage = 3
                st.rerun()

    # PDF 없이 1단계 결과로 바로 진행
    if st.button("PDF 없이 1단계 결과로 바로 진행", type="secondary"):
        st.session_state.stage2_results = [r.copy() for r in relevant_docs]
        st.session_state.stage = 3
        st.rerun()

st.divider()

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 3단계: 최종 확인 → 보고서 생성
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
st.markdown('<span class="stage-badge s3">3단계</span> **분류 최종 확인 및 보고서 초안 생성**', unsafe_allow_html=True)

if not st.session_state.stage2_results:
    st.info("2단계를 먼저 완료해주세요.")
else:
    docs = st.session_state.stage2_results
    st.caption("분류 결과를 확인하고 필요시 수정한 후 보고서를 생성하세요.")

    # 편집 가능한 분류 테이블
    CAT_OPTIONS = ["점검활동", "조치활동", "보고활동", "(제외)"]
    final_docs = []

    for i, doc in enumerate(docs):
        with st.container():
            col1, col2, col3 = st.columns([3, 1, 3])
            with col1:
                st.markdown(f"**{doc['title']}**")
                st.caption(f"{doc.get('date', '')} | {doc.get('doc_type', '')}")
            with col2:
                current_cat = doc.get("category") or "점검활동"
                if current_cat not in CAT_OPTIONS:
                    current_cat = CAT_OPTIONS[0]
                final_cat = st.selectbox(
                    "분류",
                    CAT_OPTIONS,
                    index=CAT_OPTIONS.index(current_cat),
                    key=f"cat_{i}",
                    label_visibility="collapsed"
                )
            with col3:
                evidence = doc.get("evidence") or doc.get("reason", "")
                st.caption(f"근거: {evidence[:60]}{'...' if len(evidence) > 60 else ''}")

            if doc.get("needs_review"):
                st.warning("⚠️ 검토 필요 — 분류를 직접 확인해주세요.", icon="⚠️")

            doc2 = doc.copy()
            doc2["final_category"] = final_cat if final_cat != "(제외)" else None
            if doc2["final_category"]:
                final_docs.append(doc2)

        st.divider()

    st.markdown(f"**최종 보고 대상: {len(final_docs)}건**")

    if st.button("✦ 보고서 초안 생성", type="primary"):
        if not api_key:
            st.error("API Key를 입력해주세요.")
        elif not division or not executive:
            st.error("사이드바에 부서명과 보고 대상 임원을 입력해주세요.")
        else:
            with st.spinner("보고서 초안 작성 중..."):
                draft = generate_report_draft(final_docs, period)

            st.success("초안 생성 완료!")

            # 초안 미리보기
            for cat, text in draft.items():
                with st.expander(f"■ {cat}", expanded=True):
                    edited = st.text_area(
                        f"{cat} 내용 (수정 가능)",
                        value=text,
                        height=150,
                        key=f"draft_{cat}"
                    )
                    draft[cat] = edited

            # Word 다운로드
            if st.button("📥 Word 파일 다운로드"):
                with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                    tmp_path = tmp.name
                generate_word_report(
                    draft=draft,
                    period=period,
                    division_name=division,
                    executive_name=executive,
                    output_path=tmp_path
                )
                with open(tmp_path, "rb") as f:
                    st.download_button(
                        label="📄 보고서 다운로드",
                        data=f.read(),
                        file_name=f"책무구조도_이행현황_{period.replace(' ', '')}_{division}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
                os.unlink(tmp_path)

"""
llm.py - Claude API 호출 및 분류 프롬프트 관리
"""

import anthropic
import json
import os

MODEL = "claude-opus-4-6"

def get_client():
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    return anthropic.Anthropic(api_key=api_key)

CATEGORY_GUIDE = """
[3대 활동 분류 기준]

1. 점검활동
   - 기준의 적정 마련 여부 점검 (업무처리기준, 내규, 지침 제·개정)
   - 기준의 효과적 집행·운영 여부 점검 (업무 처리 절차 적정성 확인)
   - 충실한 준수 여부 점검 (내부감사, 자체점검, 준수 모니터링)

2. 조치활동
   - 위반·미흡사항 시정개선 (시정 지시, 개선 요구)
   - 교육·훈련 지원 (준법교육 실시, 직원 교육)
   - 임직원 조사·제재 요구 (제재 심의, 조사 요청)

3. 보고활동
   - 대표이사 앞 보고 (월간/분기 이행현황 보고, 중요 사안 보고)

분류 불가 기준:
- 위 3개 활동과 무관한 일반 업무 문서 (예: 단순 대외 민원, 인사 문서 등)
"""

STAGE1_SYSTEM = f"""당신은 우리은행 내부통제 전문가입니다.
발신문서 품의서의 제목을 보고 해당 문서가 임원의 책무구조도 이행현황 보고서에 포함되어야 하는지 판단합니다.

{CATEGORY_GUIDE}

[응답 형식] 반드시 아래 JSON만 출력하고 다른 텍스트는 절대 포함하지 마세요.
{{"relevant": true, "category": "점검활동", "confidence": "high", "reason": "분류 근거 한 줄"}}
"""

STAGE2_SYSTEM = f"""당신은 우리은행 내부통제 전문가입니다.
발신문서 품의서의 본문을 읽고 책무구조도 이행현황 보고서 분류를 최종 판단합니다.

{CATEGORY_GUIDE}

[응답 형식] 반드시 아래 JSON만 출력하고 다른 텍스트는 절대 포함하지 마세요.
{{"relevant": true, "category": "점검활동", "confidence": "high", "reason": "근거", "evidence": "핵심문장"}}
"""

STAGE3_SYSTEM = """당신은 우리은행 내부통제 담당자입니다.
분류된 문서 목록을 바탕으로 임원의 책무구조도 이행현황 보고서 본문을 작성합니다.
공식 은행 보고서 문체(격식체, 간결)를 사용하고 ~하였음 종결어미를 사용하세요."""


def classify_by_title(title: str, date: str = "", doc_type: str = "") -> dict:
    client = get_client()
    user_msg = f"문서제목: {title}\n일자: {date}\n문서유형: {doc_type}"
    response = client.messages.create(
        model=MODEL, max_tokens=300, system=STAGE1_SYSTEM,
        messages=[{"role": "user", "content": user_msg}]
    )
    return json.loads(response.content[0].text.strip())


def classify_by_content(title: str, content: str, stage1_result: dict) -> dict:
    client = get_client()
    content_trimmed = content[:2000]
    user_msg = f"문서제목: {title}\n1차분류: {stage1_result.get('category')}\n\n[본문]\n{content_trimmed}"
    response = client.messages.create(
        model=MODEL, max_tokens=400, system=STAGE2_SYSTEM,
        messages=[{"role": "user", "content": user_msg}]
    )
    return json.loads(response.content[0].text.strip())


def generate_report_draft(classified_docs: list, period: str) -> dict:
    client = get_client()
    groups = {"점검활동": [], "조치활동": [], "보고활동": []}
    for doc in classified_docs:
        cat = doc.get("final_category") or doc.get("category")
        if cat in groups:
            evidence = doc.get("evidence", "")
            entry = f"- {doc.get('title', '')} ({doc.get('date', '')})"
            if evidence:
                entry += f" / 근거: {evidence}"
            groups[cat].append(entry)

    result = {}
    for category, items in groups.items():
        if not items:
            result[category] = f"해당 기간({period}) 중 {category} 관련 사항 없음."
            continue
        user_msg = f"[대상기간] {period}\n[활동구분] {category}\n[문서목록]\n" + "\n".join(items)
        response = client.messages.create(
            model=MODEL, max_tokens=600, system=STAGE3_SYSTEM,
            messages=[{"role": "user", "content": user_msg}]
        )
        result[category] = response.content[0].text.strip()
    return result

"""인플루언서 프로필 자동 생성 유틸리티

DuckDuckGo 웹 검색으로 인플루언서의 description과 카테고리를 자동 생성합니다.
Instagram 스크래핑 없이 동작하며, 스크래핑 데이터가 있으면 보완 소스로 활용합니다.
"""

import json
import re
from typing import Optional

VALID_CATEGORIES = ["뷰티", "패션", "테크", "푸드", "여행", "피트니스", "게임", "음악", "교육", "라이프스타일"]


def generate_profile_from_web(
    name: str,
    instagram_username: Optional[str] = None,
    hint: Optional[str] = None,
) -> dict:
    """웹 검색으로 인플루언서 description + 카테고리 자동 생성

    Args:
        name:                인플루언서 이름 (예: "김소영")
        instagram_username:  Instagram 계정명 (예: "soyoung_beauty") - 선택
        hint:                동명이인 구별용 추가 키워드 (예: "솔로지옥 5") - 선택
                             동명이인이 많은 경우 검색 쿼리에 포함해 정확도를 높임

    Returns:
        {
            "description": "한 줄 설명 (정보 없으면 None)",
            "categories": ["뷰티"],          # VALID_CATEGORIES 내 값만
            "confidence": "high|medium|low", # 검색 결과 충분도
        }
    """
    from ddgs import DDGS
    from llama_index.core import Settings as LlamaSettings

    _NULL_LIKE = {"null", "none", "없음", "미상", "정보 없음", "n/a", ""}

    # Neo4j에 '@handle' 형식으로 저장된 경우 @ 제거 (DDGS 검색 품질 향상)
    handle = instagram_username.lstrip("@") if instagram_username else None

    # 쿼리용 이름: 괄호 내 영문 표기 제거 ("히밥(Heebab)" → "히밥")
    import re as _re
    query_name = _re.sub(r"\(.*?\)", "", name).strip() or name

    # 검색 쿼리 구성
    queries = []
    if hint:
        # 힌트가 있으면 힌트 쿼리를 최우선으로 배치 (동명이인 오염 차단)
        queries.append(f"{query_name} {hint}")
        queries.append(f"{query_name} {hint} 방송 화제")
    if handle:
        queries.append(f"{handle} 인스타그램")
        queries.append(f"{query_name} 방송 출연 화제")
        queries.append(f"{query_name} 유튜브")
    else:
        queries.append(f"{query_name} 인플루언서 인스타그램")
        queries.append(f"{query_name} 방송 출연 예능 화제")
        queries.append(f"{query_name} 유튜브 채널")

    snippets = []
    for q in queries:
        try:
            with DDGS() as ddgs:
                hits = list(ddgs.text(q, region="kr-kr", max_results=2))
                for h in hits:
                    body = h.get("body", "")[:100]
                    snippets.append(f"[{h.get('title', '')}] {body}")
        except Exception as e:
            print(f"    [DDGS 오류] '{q}': {e}")
    print(f"    [검색] {name}: {len(snippets)}개 snippet 수집 ({len(queries)}개 쿼리)")

    # 검색 결과가 없으면 handle만으로 최소 description 생성
    if not snippets:
        if handle:
            return {
                "description": f"인스타그램 @{handle} 계정으로 활동하는 크리에이터.",
                "categories": [],
                "confidence": "low",
            }
        return {"description": None, "categories": [], "confidence": "low"}

    context = "\n".join(f"{i+1}. {s}" for i, s in enumerate(snippets[:5]))

    # handle을 힌트로 추가해 LLM이 동명이인을 구별하게 함
    handle_hint = f" (인스타그램 계정: @{handle})" if handle else ""
    prompt = (
        f"다음은 인플루언서 '{name}'{handle_hint}에 대한 웹 검색 결과입니다.\n\n"
        f"{context}\n\n"
        f"위 결과에서 인플루언서 '{name}'{handle_hint}의 활동 특성을 1~2문장으로 작성하세요.\n"
        f"방송/예능 출연 이력, 화제가 됐던 유튜브 영상, 최근 인기 콘텐츠 등 구체적인 활동이 있으면 반드시 포함하세요.\n"
        f"동명이인(배우, 정치인 등)이 섞여 있어도 인플루언서 관련 내용만 사용하세요.\n"
        f"관련 정보가 전혀 없으면 handle/이름 기반으로 유추해도 됩니다.\n"
        f"주의: '그', '그녀' 등 성별 대명사를 절대 사용하지 마세요. '이 크리에이터는', '~하는 인플루언서' 등 성별 중립 표현만 사용하세요.\n\n"
        f"아래 JSON 형식으로만 답하세요:\n"
        f"{{\n"
        f'  "description": "콘텐츠 특성 1~2문장",\n'
        f'  "categories": ["다음 중 해당하는 것만: {", ".join(VALID_CATEGORIES)}"],\n'
        f'  "confidence": "high/medium/low"\n'
        f"}}"
    )

    try:
        response = str(LlamaSettings.llm.complete(prompt, max_tokens=400)).strip()
        print(f"    [LLM 원본] {response[:300]}")
        m = re.search(r"\{[\s\S]*\}", response)
        if not m:
            print(f"    [LLM 경고] JSON 블록을 찾지 못함")
        if m:
            parsed = json.loads(m.group())
            parsed["categories"] = [c for c in parsed.get("categories", []) if c in VALID_CATEGORIES]

            # description null-like 정규화
            desc = parsed.get("description")
            if not desc or (isinstance(desc, str) and desc.lower().strip() in _NULL_LIKE):
                parsed["description"] = None

            # description이 없으면 단순 재시도
            if not parsed.get("description"):
                fallback = str(LlamaSettings.llm.complete(
                    f"'{name}'{handle_hint}이 어떤 SNS 활동을 하는지 한 문장으로만 답하세요:\n{context}",
                    max_tokens=200,
                )).strip()
                if fallback and fallback.lower().strip() not in _NULL_LIKE:
                    parsed["description"] = fallback

            # 그래도 없으면 handle 기반 최소 description
            if not parsed.get("description") and handle:
                parsed["description"] = f"인스타그램 @{handle} 계정으로 활동하는 크리에이터."

            return parsed
    except Exception as _e:
        print(f"    [LLM 오류] {type(_e).__name__}: {_e}")

    # 완전 실패 시 handle 기반 최소값 반환
    fallback_desc = f"인스타그램 @{handle} 계정으로 활동하는 크리에이터." if handle else None
    return {"description": fallback_desc, "categories": [], "confidence": "low"}


def generate_profile_from_posts(posts: list) -> dict:
    """스크래핑한 게시물로 description + 카테고리 자동 생성

    스크래퍼가 동작할 때 사용. posts는 RawPost 리스트 또는
    {"caption": ..., "hashtags": [...]} 딕셔너리 리스트.

    Args:
        posts: 게시글 리스트 (최근 20개 권장)

    Returns:
        generate_profile_from_web 와 동일한 구조
    """
    from llama_index.core import Settings as LlamaSettings

    if not posts:
        return {"description": None, "categories": [], "confidence": "low"}

    # 해시태그와 캡션 앞부분 추출
    samples = []
    for p in posts[:15]:
        if hasattr(p, "hashtags"):  # RawPost 객체
            tags = " ".join(p.hashtags[:10])
            cap = p.caption[:80] if p.caption else ""
        else:  # dict
            tags = " ".join(p.get("hashtags", [])[:10])
            cap = p.get("caption", "")[:80]
        samples.append(f"{cap} {tags}".strip())

    context = "\n".join(f"{i+1}. {s}" for i, s in enumerate(samples) if s)

    prompt = (
        f"다음은 인플루언서의 최근 Instagram 게시글 캡션과 해시태그입니다.\n\n"
        f"{context}\n\n"
        f"위 정보를 바탕으로 아래 JSON 형식으로만 간결하게 답하세요.\n"
        f"주의: '그', '그녀' 등 성별 대명사를 절대 사용하지 마세요. '이 크리에이터는', '~하는 인플루언서' 등 성별 중립 표현만 사용하세요.\n"
        f"{{\n"
        f'  "description": "콘텐츠 특성 1~2문장 (핵심 활동 중심)",\n'
        f'  "categories": ["다음 중 해당하는 것만: {", ".join(VALID_CATEGORIES)}"],\n'
        f'  "confidence": "high/medium/low"\n'
        f"}}"
    )

    try:
        response = str(LlamaSettings.llm.complete(prompt)).strip()
        m = re.search(r"\{[\s\S]*\}", response)
        if m:
            parsed = json.loads(m.group())
            parsed["categories"] = [c for c in parsed.get("categories", []) if c in VALID_CATEGORIES]
            return parsed
    except Exception:
        pass

    return {"description": None, "categories": [], "confidence": "low"}

"""비광고 피드 20개 수집 + 피드별 분위기 요약 + 전체 피드 성향 분석"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import re
from adapters.inbound.instagram.scraper_bs4 import InstagramScraperBS4, RawPost
from adapters.inbound.instagram.ad_classifier import EXPLICIT_AD_TAGS

# ── 광고 판단 ──────────────────────────────────────────────────────────────

# 명시적 광고 키워드 패턴 (해시태그 외 본문 텍스트 검사용)
_AD_PATTERN = re.compile(
    r"제공\s*받았습니다|제공받음|협업|파트너십|할인\s*코드|구매\s*링크|링크\s*인\s*바이오"
    r"|sponsored|유료\s*광고|협찬|제품\s*제공|무상\s*제공",
    re.IGNORECASE,
)

def is_ad(post: RawPost) -> bool:
    """광고글 여부 판단 (규칙 기반, LLM 불필요)"""
    # 1. 명시적 해시태그
    hashtags_lower = {tag.lower() for tag in post.hashtags}
    if hashtags_lower & EXPLICIT_AD_TAGS:
        return True
    # 2. 본문 키워드
    if _AD_PATTERN.search(post.caption):
        return True
    return False


# ── LLM 설정 ───────────────────────────────────────────────────────────────

def _build_llm():
    """프로젝트 settings 기반으로 LLM 생성"""
    from config.settings import Settings
    settings = Settings()
    provider = settings.llm_provider

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=settings.llm_model or "GPT-OSS-20B",
            base_url=settings.ollama_base_url,
            temperature=0.3,
        )
    elif provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            api_key=settings.openai_api_key,
            model=settings.llm_model or "gpt-4o-mini",
            temperature=0.3,
        )
    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            api_key=settings.anthropic_api_key,
            model=settings.llm_model or "claude-haiku-4-5-20251001",
            temperature=0.3,
        )
    raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")


# ── 분위기 요약 ────────────────────────────────────────────────────────────

_VIBE_PROMPT = """다음 Instagram 게시글 캡션을 읽고, 이 게시글의 분위기/느낌을 한 문장(20자 이내)으로 요약해주세요.
예: "일상 브이로그 감성", "여행 힐링 무드", "유머 코드 가득", "감성적인 자기표현"

캡션:
{caption}

한 문장으로만 답하세요."""

_OVERALL_PROMPT = """다음은 인스타그램 인플루언서 @{username}의 일반 피드글 {count}개의 분위기 요약입니다.

{vibe_list}

이 인플루언서의 전반적인 피드 성향을 3~5문장으로 분석해주세요.
- 주로 어떤 콘텐츠를 올리는지
- 어떤 감성/톤인지
- 팔로워에게 어떤 이미지로 보이는지"""

def summarize_vibe(llm, caption: str) -> str:
    from langchain_core.messages import HumanMessage
    try:
        resp = llm.invoke([HumanMessage(content=_VIBE_PROMPT.format(caption=caption[:300]))])
        return resp.content.strip()
    except Exception as e:
        return f"(요약 실패: {e})"

def analyze_overall(llm, username: str, vibes: list[str]) -> str:
    from langchain_core.messages import HumanMessage
    vibe_list = "\n".join(f"- {v}" for v in vibes)
    try:
        resp = llm.invoke([HumanMessage(content=_OVERALL_PROMPT.format(
            username=username,
            count=len(vibes),
            vibe_list=vibe_list,
        ))])
        return resp.content.strip()
    except Exception as e:
        return f"(전체 분석 실패: {e})"


# ── 메인 ───────────────────────────────────────────────────────────────────

USERNAME = "__haeppy"
TARGET_NON_AD = 20
FETCH_LIMIT = 60    # 광고 포함 수집량 (광고가 많을 경우를 대비해 여유분)

print(f"@{USERNAME} 피드 수집 중... (비광고 {TARGET_NON_AD}개 목표, 최대 {FETCH_LIMIT}개 탐색)")

scraper = InstagramScraperBS4()
raw_posts = scraper.fetch_posts(USERNAME, max_posts=FETCH_LIMIT)

# 광고 / 비광고 분리
ad_posts    = [p for p in raw_posts if is_ad(p)]
non_ad_posts = [p for p in raw_posts if not is_ad(p)][:TARGET_NON_AD]

print(f"\n전체 {len(raw_posts)}개 수집 → 광고 {len(ad_posts)}개 제외 → 비광고 {len(non_ad_posts)}개 선택\n")
print("=" * 60)

# LLM 초기화
print("LLM 초기화 중...")
llm = _build_llm()

# 피드별 출력 + 분위기 요약
vibes = []
for i, post in enumerate(non_ad_posts, 1):
    vibe = summarize_vibe(llm, post.caption)
    vibes.append(vibe)

    print(f"\n[{i:02d}] {post.posted_at.strftime('%Y-%m-%d')}  {post.post_url}")
    print(f"  분위기: {vibe}")
    print(f"  좋아요: {post.likes:,}  해시태그: {post.hashtags or '없음'}")
    caption_preview = post.caption[:80].replace("\n", " ")
    print(f"  캡션:   {caption_preview}...")

# 전체 피드 성향 분석
print("\n" + "=" * 60)
print(f"▶ @{USERNAME} 전체 피드 성향 분석")
print("=" * 60)
overall = analyze_overall(llm, USERNAME, vibes)
print(overall)

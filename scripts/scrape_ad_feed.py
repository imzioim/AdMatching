"""Instagram 광고 피드 수집 + 분석 → JSON 파일 저장

실행:
    uv run python scripts/scrape_ad_feed.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import json
import re
from datetime import datetime, timezone

from adapters.inbound.instagram.scraper_bs4 import InstagramScraperBS4, RawPost
from adapters.inbound.instagram.ad_classifier import EXPLICIT_AD_TAGS

OUTPUT_DIR = Path(__file__).parent.parent / "data" / "feed_analysis"

# ── 광고 판단 (규칙 기반) ──────────────────────────────────────────────────

_AD_PATTERN = re.compile(
    r"제공\s*받았습니다|제공받음|협업|파트너십|할인\s*코드|구매\s*링크|링크\s*인\s*바이오"
    r"|sponsored|유료\s*광고|협찬|제품\s*제공|무상\s*제공",
    re.IGNORECASE,
)

def is_ad(post: RawPost) -> bool:
    hashtags_lower = {tag.lower() for tag in post.hashtags}
    if hashtags_lower & EXPLICIT_AD_TAGS:
        return True
    if _AD_PATTERN.search(post.caption):
        return True
    return False


# ── LLM ───────────────────────────────────────────────────────────────────

def _build_llm():
    from config.settings import Settings
    settings = Settings()
    provider = settings.llm_provider

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=settings.llm_model or "GPT-OSS-20B", base_url=settings.ollama_base_url, temperature=0.3)
    elif provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(api_key=settings.openai_api_key, model=settings.llm_model or "gpt-4o-mini", temperature=0.3)
    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(api_key=settings.anthropic_api_key, model=settings.llm_model or "claude-haiku-4-5-20251001", temperature=0.3)
    raise ValueError(f"지원하지 않는 LLM 프로바이더: {provider}")


_AD_VIBE_PROMPT = """다음은 Instagram 광고 게시글 캡션입니다.
이 광고가 어떤 종류의 광고인지 한 문장(20자 이내)으로 요약해주세요.
예: "뷰티 제품 협찬 광고", "여행지 홍보 콘텐츠", "패션 브랜드 협업", "건강식품 할인 프로모션"

캡션:
{caption}

반드시 한국어로만 한 문장으로 답하세요."""

_AD_REACTION_PROMPT = """다음은 Instagram 광고 게시글에 달린 댓글들입니다.

댓글:
{comments}

이 댓글들을 읽고 사람들의 전반적인 반응 감정을 분석해주세요.
1. 반응 요약: 한 문장(30자 이내)으로 요약
2. 감정 분류: "긍정", "부정", "중립" 중 하나만 선택

반드시 아래 형식으로만 한국어로 답하세요:
반응: <요약 문장>
감정: <긍정|부정|중립>"""

_AD_OVERALL_PROMPT = """다음은 인스타그램 인플루언서 @{username}의 광고 피드글 {count}개의 분석 결과입니다.

{ad_list}

이 인플루언서의 광고 활동 성향을 3~5문장으로 분석해주세요.
- 주로 어떤 카테고리의 광고를 진행하는지
- 광고 콘텐츠의 톤과 스타일
- 팔로워들의 광고에 대한 반응 경향

주의: 성별을 알 수 없으므로 '그', '그녀' 같은 성별 대명사 대신 '이 인플루언서'로만 지칭하세요."""


def summarize_ad_vibe(llm, caption: str) -> str:
    from langchain_core.messages import HumanMessage
    try:
        resp = llm.invoke([HumanMessage(content=_AD_VIBE_PROMPT.format(caption=caption[:300]))])
        return resp.content.strip()
    except Exception as e:
        return f"(요약 실패: {e})"


def analyze_ad_reaction(llm, comments: list) -> tuple[str, str]:
    """댓글 반응 분석. (반응 요약, 감정) 튜플 반환."""
    from langchain_core.messages import HumanMessage
    if not comments:
        return "(댓글 없음)", "중립"
    comments_text = "\n".join(f"- {c[:100]}" for c in comments[:15])
    try:
        resp = llm.invoke([HumanMessage(content=_AD_REACTION_PROMPT.format(comments=comments_text))])
        text = resp.content.strip()

        reaction = "(분석 실패)"
        sentiment = "중립"

        for line in text.splitlines():
            if line.startswith("반응:"):
                reaction = line.removeprefix("반응:").strip()
            elif line.startswith("감정:"):
                raw_sentiment = line.removeprefix("감정:").strip()
                if raw_sentiment in ("긍정", "부정", "중립"):
                    sentiment = raw_sentiment

        return reaction, sentiment
    except Exception as e:
        return f"(반응 분석 실패: {e})", "중립"


def analyze_ad_overall(llm, username: str, ad_vibes: list) -> str:
    from langchain_core.messages import HumanMessage
    ad_list = "\n".join(f"- {v}" for v in ad_vibes)
    try:
        resp = llm.invoke([HumanMessage(content=_AD_OVERALL_PROMPT.format(
            username=username, count=len(ad_vibes), ad_list=ad_list,
        ))])
        return resp.content.strip()
    except Exception as e:
        return f"(전체 분석 실패: {e})"


# ── Neo4j 저장 ────────────────────────────────────────────────────────────

def _save_to_neo4j(settings, username: str, raw_posts: list, posts_analysis: list):
    """분석된 광고 게시글을 Neo4j에 저장"""
    from uuid import uuid5, NAMESPACE_DNS
    from adapters.outbound.persistence.neo4j.database import Neo4jDatabase
    from adapters.outbound.persistence.neo4j.ad_post_repository import AdPostRepository
    from domain.entities.ad_post import AdPost
    from domain.enums.platform_type import PlatformType

    if not settings.neo4j_uri:
        print("Neo4j 설정이 없어 저장을 건너뜁니다.")
        return

    # username으로 결정론적 UUID 생성 (같은 username → 항상 같은 UUID)
    influencer_id = uuid5(NAMESPACE_DNS, f"instagram:{username}")

    db = Neo4jDatabase(
        uri=settings.neo4j_uri,
        username=settings.neo4j_username,
        password=settings.neo4j_password,
    )

    if not db.verify_connectivity():
        print("Neo4j 연결 실패 - Neo4j 저장을 건너뜁니다.")
        return

    repo = AdPostRepository(db)
    saved = 0

    for raw, analysis in zip(raw_posts, posts_analysis):
        ad_post = AdPost.create(
            influencer_id=influencer_id,
            platform=PlatformType.INSTAGRAM,
            post_url=raw.post_url,
            caption=raw.caption,
            hashtags=raw.hashtags,
            posted_at=raw.posted_at,
            ad_category=analysis["ad_vibe"],
            ai_reason=analysis["reaction"],
            confidence=1.0,  # 규칙 기반 필터링으로 광고 확정
        )
        repo.save(ad_post)
        saved += 1

    db.close()
    print(f"Neo4j 저장 완료: {saved}개 광고 게시글")


# ── 메인 ───────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  Instagram 광고 피드 분석기")
    print("=" * 60)
    username = input("\n인스타그램 아이디를 입력하세요 (@ 없이): ").strip().lstrip("@")
    if not username:
        print("아이디를 입력해주세요.")
        sys.exit(1)

    target = input("수집할 광고 피드 수 (기본 20): ").strip()
    target = int(target) if target.isdigit() else 20
    fetch_limit = target * 3  # 비광고 포함 여유분

    print(f"\n@{username} 피드 수집 중... (광고 {target}개 목표, 최대 {fetch_limit}개 탐색)\n")

    from config.settings import Settings
    _settings = Settings()
    scraper = InstagramScraperBS4(
        login_username=_settings.instagram_username,
        login_password=_settings.instagram_password,
    )
    raw_posts = scraper.fetch_posts(username, max_posts=fetch_limit)

    non_ad_posts = [p for p in raw_posts if not is_ad(p)]
    ad_posts     = [p for p in raw_posts if is_ad(p)][:target]

    print(f"전체 {len(raw_posts)}개 수집 → 비광고 {len(non_ad_posts)}개 제외 → 광고 {len(ad_posts)}개 선택\n")
    print("=" * 60)

    print("LLM 초기화 중...")
    llm = _build_llm()

    ad_vibes = []
    posts_data = []

    for i, post in enumerate(ad_posts, 1):
        vibe = summarize_ad_vibe(llm, post.caption)
        reaction, sentiment = analyze_ad_reaction(llm, post.comments)
        ad_vibes.append(vibe)

        print(f"\n[{i:02d}] {post.posted_at.strftime('%Y-%m-%d')}  {post.post_url}")
        print(f"  광고 유형: {vibe}")
        print(f"  반응:     {reaction}  [{sentiment}]  ({len(post.comments)}개 댓글 수집)")
        print(f"  좋아요:   {post.likes:,}  해시태그: {post.hashtags or '없음'}")
        print(f"  캡션:     {post.caption[:80].replace(chr(10), ' ')}...")

        posts_data.append({
            "rank": i,
            "shortcode": post.shortcode,
            "post_url": post.post_url,
            "posted_at": post.posted_at.strftime("%Y-%m-%d"),
            "likes": post.likes,
            "hashtags": post.hashtags,
            "ad_vibe": vibe,
            "reaction": reaction,
            "sentiment": sentiment,
            "comment_count_collected": len(post.comments),
            "comments": post.comments,
            "caption": post.caption,
        })

    print("\n" + "=" * 60)
    print(f"▶ @{username} 광고 활동 전체 분석")
    print("=" * 60)
    overall = analyze_ad_overall(llm, username, ad_vibes)
    print(overall)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"{username}_{timestamp}_ad.json"

    result = {
        "username": username,
        "scraped_at": datetime.now(tz=timezone.utc).isoformat(),
        "stats": {
            "total_fetched": len(raw_posts),
            "non_ad_count": len(non_ad_posts),
            "ad_count": len(ad_posts),
        },
        "overall_analysis": overall,
        "posts": posts_data,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n파일 저장 완료: {output_path}")

    print("\nNeo4j에 저장 중...")
    _save_to_neo4j(_settings, username, ad_posts, posts_data)


if __name__ == "__main__":
    main()

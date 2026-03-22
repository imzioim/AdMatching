"""Instagram 비광고 피드 수집 + 분위기 분석 → JSON 파일 저장

실행:
    uv run python scripts/scrape_non_ad_feed.py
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


_VIBE_PROMPT = """다음 Instagram 게시글 캡션을 읽고, 분위기/느낌을 한 문장(20자 이내)으로 요약해주세요.
예: "일상 브이로그 감성", "여행 힐링 무드", "유머 코드 가득", "감성적인 자기표현"

캡션:
{caption}

반드시 한국어로만 한 문장으로 답하세요."""

_REACTION_PROMPT = """다음은 Instagram 게시글에 달린 댓글들입니다.

댓글:
{comments}

이 댓글들을 읽고 사람들의 전반적인 반응을 한 문장(30자 이내)으로 요약해주세요.
예: "공감과 응원 댓글 다수", "귀엽다는 반응 압도적", "질문과 정보 요청 많음", "감동받았다는 반응"

반드시 한국어로만 한 문장으로 답하세요."""

_OVERALL_PROMPT = """다음은 인스타그램 인플루언서 @{username}의 일반 피드글 {count}개의 분위기 요약입니다.

{vibe_list}

이 인플루언서의 전반적인 피드 성향을 3~5문장으로 분석해주세요.
- 주로 어떤 콘텐츠를 올리는지
- 어떤 감성/톤인지
- 팔로워에게 어떤 이미지로 보이는지

주의: 성별을 알 수 없으므로 '그', '그녀' 같은 성별 대명사 대신 '이 인플루언서'로만 지칭하세요."""

def summarize_vibe(llm, caption: str) -> str:
    from langchain_core.messages import HumanMessage
    try:
        resp = llm.invoke([HumanMessage(content=_VIBE_PROMPT.format(caption=caption[:300]))])
        return resp.content.strip()
    except Exception as e:
        return f"(요약 실패: {e})"

def analyze_reaction(llm, comments: list) -> str:
    from langchain_core.messages import HumanMessage
    if not comments:
        return "(댓글 없음)"
    comments_text = "\n".join(f"- {c[:100]}" for c in comments[:15])
    try:
        resp = llm.invoke([HumanMessage(content=_REACTION_PROMPT.format(comments=comments_text))])
        return resp.content.strip()
    except Exception as e:
        return f"(반응 분석 실패: {e})"

def analyze_overall(llm, username: str, vibes: list) -> str:
    from langchain_core.messages import HumanMessage
    vibe_list = "\n".join(f"- {v}" for v in vibes)
    try:
        resp = llm.invoke([HumanMessage(content=_OVERALL_PROMPT.format(
            username=username, count=len(vibes), vibe_list=vibe_list,
        ))])
        return resp.content.strip()
    except Exception as e:
        return f"(전체 분석 실패: {e})"


# ── 메인 ───────────────────────────────────────────────────────────────────

def main():
    # 터미널에서 아이디 입력받기
    print("=" * 60)
    print("  Instagram 비광고 피드 분석기")
    print("=" * 60)
    username = input("\n인스타그램 아이디를 입력하세요 (@ 없이): ").strip().lstrip("@")
    if not username:
        print("아이디를 입력해주세요.")
        sys.exit(1)

    target = input("수집할 비광고 피드 수 (기본 20): ").strip()
    target = int(target) if target.isdigit() else 20
    fetch_limit = target * 3  # 광고 포함 여유분

    print(f"\n@{username} 피드 수집 중... (비광고 {target}개 목표, 최대 {fetch_limit}개 탐색)\n")

    # 스크래핑
    from config.settings import Settings
    _settings = Settings()
    scraper = InstagramScraperBS4(
        login_username=_settings.instagram_username,
        login_password=_settings.instagram_password,
    )
    raw_posts = scraper.fetch_posts(username, max_posts=fetch_limit)

    ad_posts     = [p for p in raw_posts if is_ad(p)]
    non_ad_posts = [p for p in raw_posts if not is_ad(p)][:target]

    print(f"전체 {len(raw_posts)}개 수집 → 광고 {len(ad_posts)}개 제외 → 비광고 {len(non_ad_posts)}개 선택\n")
    print("=" * 60)

    # LLM 분석
    print("LLM 초기화 중...")
    llm = _build_llm()

    vibes = []
    posts_data = []

    for i, post in enumerate(non_ad_posts, 1):
        vibe = summarize_vibe(llm, post.caption)
        reaction = analyze_reaction(llm, post.comments)
        vibes.append(vibe)

        print(f"\n[{i:02d}] {post.posted_at.strftime('%Y-%m-%d')}  {post.post_url}")
        print(f"  분위기: {vibe}")
        print(f"  반응:   {reaction}  ({len(post.comments)}개 댓글 수집)")
        print(f"  좋아요: {post.likes:,}  해시태그: {post.hashtags or '없음'}")
        print(f"  캡션:   {post.caption[:80].replace(chr(10), ' ')}...")

        posts_data.append({
            "rank": i,
            "shortcode": post.shortcode,
            "post_url": post.post_url,
            "posted_at": post.posted_at.strftime("%Y-%m-%d"),
            "likes": post.likes,
            "hashtags": post.hashtags,
            "vibe": vibe,
            "reaction": reaction,
            "comment_count_collected": len(post.comments),
            "comments": post.comments,
            "caption": post.caption,
        })

    # 전체 분석
    print("\n" + "=" * 60)
    print(f"▶ @{username} 전체 피드 성향 분석")
    print("=" * 60)
    overall = analyze_overall(llm, username, vibes)
    print(overall)

    # JSON 파일 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"{username}_{timestamp}.json"

    result = {
        "username": username,
        "scraped_at": datetime.now(tz=timezone.utc).isoformat(),
        "stats": {
            "total_fetched": len(raw_posts),
            "ad_count": len(ad_posts),
            "non_ad_count": len(non_ad_posts),
        },
        "overall_analysis": overall,
        "posts": posts_data,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n파일 저장 완료: {output_path}")


if __name__ == "__main__":
    main()

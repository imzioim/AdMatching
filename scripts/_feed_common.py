"""Instagram 피드 수집/분석 스크립트 공통 모듈"""
import re
from pathlib import Path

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

def build_llm():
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


# ── 스크래퍼 ─────────────────────────────────────────────────────────────

def build_scraper() -> InstagramScraperBS4:
    from config.settings import Settings
    settings = Settings()
    return InstagramScraperBS4(
        login_username=settings.instagram_username,
        login_password=settings.instagram_password,
    )

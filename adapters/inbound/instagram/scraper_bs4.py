"""Instagram 게시글 스크래퍼 (Playwright + BeautifulSoup 기반)

Instagram은 JavaScript SPA라 requests 단독 사용 불가.
Playwright로 브라우저를 실행해 JS 렌더링 후 BeautifulSoup으로 파싱합니다.

사전 설치:
    uv pip install playwright beautifulsoup4
    uv run playwright install chromium

사용법:
    # 비로그인 (공개 계정만 가능)
    scraper = InstagramScraperBS4()
    posts = scraper.fetch_posts("target_username", max_posts=20)

    # 로그인 (비공개 계정 또는 더 안정적인 수집)
    scraper = InstagramScraperBS4(login_username="id", login_password="pw")
    posts = scraper.fetch_posts("target_username", max_posts=50)
"""

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

SESSION_DIR = Path(__file__).parent.parent.parent.parent / ".instagram_sessions"


@dataclass
class RawPost:
    """스크래핑한 게시글 원본 데이터 (AI 분류 전 단계)"""

    shortcode: str                      # 게시글 고유 코드 (URL의 /p/{shortcode}/)
    post_url: str                       # 게시글 전체 URL
    caption: str                        # 게시글 본문
    hashtags: List[str]                 # 해시태그 리스트 (예: ["#광고", "#뷰티"])
    posted_at: datetime                 # 게시글 작성 시각
    likes: int                          # 좋아요 수
    username: str                       # 계정명
    comments: List[str] = field(default_factory=list)  # 상위 댓글 텍스트 목록


class InstagramScraperBS4:
    """Playwright + BeautifulSoup을 사용해 Instagram 게시글을 수집하는 스크래퍼"""

    def __init__(
        self,
        request_delay: float = 2.0,
        login_username: Optional[str] = None,
        login_password: Optional[str] = None,
        headless: bool = False,          # False로 설정하면 브라우저 창이 보임 (디버깅용)
    ):
        self.request_delay = request_delay
        self._login_username = login_username
        self._login_password = login_password
        self._headless = headless

    def _session_file(self) -> Optional[Path]:
        if not self._login_username:
            return None
        return SESSION_DIR / f"{self._login_username}_playwright.json"

    # ------------------------------------------------------------------
    # 공개 API
    # ------------------------------------------------------------------

    def fetch_posts(self, username: str, max_posts: int = 50) -> List[RawPost]:
        """특정 계정의 게시글을 최신순으로 수집

        Args:
            username:  Instagram 계정명 (@ 없이)
            max_posts: 최대 수집 게시글 수 (기본 50개)

        Returns:
            RawPost 리스트 (최신순)
        """
        try:
            from playwright.sync_api import sync_playwright
            from bs4 import BeautifulSoup
        except ImportError as e:
            raise ImportError(
                f"필수 패키지가 없습니다: {e}\n"
                "설치 명령:\n"
                "  uv pip install playwright beautifulsoup4\n"
                "  uv run playwright install chromium"
            )

        raw_posts: List[RawPost] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self._headless)
            context = self._build_context(browser)
            page = context.new_page()

            try:
                if self._login_username:
                    self._ensure_login(page)

                post_urls = self._collect_post_urls(page, username, max_posts)
                logger.info(f"게시글 URL 수집 완료: {len(post_urls)}개")

                for i, url in enumerate(post_urls):
                    try:
                        html = self._fetch_page(page, url)
                        soup = BeautifulSoup(html, "html.parser")
                        comments = self._fetch_comments(page, html)
                        post = self._parse_post(soup, url, username)
                        if post:
                            post.comments = comments
                            raw_posts.append(post)
                    except Exception as e:
                        logger.warning(f"게시글 파싱 실패 (건너뜀): {url} - {e}")

                    if i < len(post_urls) - 1:
                        time.sleep(self.request_delay)

            finally:
                self._save_session(context)
                browser.close()

        logger.info(f"수집 완료: @{username} → {len(raw_posts)}개 게시글")
        return raw_posts

    # ------------------------------------------------------------------
    # 내부 메서드 - 브라우저 / 세션
    # ------------------------------------------------------------------

    def _build_context(self, browser):
        """브라우저 컨텍스트 생성. 저장된 세션이 있으면 로드."""
        session_file = self._session_file()
        storage_state = str(session_file) if (session_file and session_file.exists()) else None

        context = browser.new_context(
            storage_state=storage_state,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
            locale="ko-KR",
        )
        if storage_state:
            logger.info(f"세션 파일로 로그인: {session_file}")

        # Chrome에서 추출한 쿠키 파일이 있으면 주입
        chrome_cookies_path = SESSION_DIR / "chrome_cookies.json"
        if chrome_cookies_path.exists():
            import json as _json
            with open(chrome_cookies_path, encoding="utf-8") as f:
                raw = _json.load(f)
            cookies = []
            for c in raw:
                cookie = {
                    "name": c["name"],
                    "value": c["value"],
                    "domain": c.get("domain", ".instagram.com"),
                    "path": c.get("path", "/"),
                    "httpOnly": c.get("httpOnly", False),
                    "secure": c.get("secure", False),
                }
                if "expirationDate" in c:
                    cookie["expires"] = int(c["expirationDate"])
                cookies.append(cookie)
            context.add_cookies(cookies)
            logger.info(f"Chrome 쿠키 {len(cookies)}개 주입 완료")

        return context

    def _save_session(self, context) -> None:
        """현재 세션을 파일로 저장 (다음 실행 시 재사용)"""
        session_file = self._session_file()
        if session_file is None:
            return
        try:
            SESSION_DIR.mkdir(exist_ok=True)
            context.storage_state(path=str(session_file))
            logger.info(f"세션 저장 완료: {session_file}")
        except Exception as e:
            logger.warning(f"세션 저장 실패: {e}")

    def _ensure_login(self, page) -> None:
        """로그인 상태 확인. 로그아웃 상태면 자격증명으로 로그인."""
        # 로그인 페이지로 직접 이동
        page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(2000)

        # 이미 로그인된 경우 (로그인 페이지가 아닌 홈으로 리다이렉트됨)
        if "accounts/login" not in page.url:
            logger.info("이미 로그인 상태 (세션 유효)")
            return

        if not self._login_password:
            logger.warning("로그인 필요하지만 비밀번호 없음. 비로그인으로 진행합니다.")
            return

        logger.info(f"Instagram 로그인 시도: {self._login_username}")
        try:
            page.wait_for_selector('input[name="username"]', timeout=10_000)
            page.fill('input[name="username"]', self._login_username)
            page.fill('input[name="password"]', self._login_password)
            page.click('button[type="submit"]')
            # 로그인 후 중간 팝업(로그인 정보 저장 등) 대기
            page.wait_for_timeout(5000)
            logger.info("로그인 완료")
        except Exception as e:
            logger.warning(f"로그인 실패, 비로그인으로 계속: {e}")

    # ------------------------------------------------------------------
    # 내부 메서드 - 스크래핑
    # ------------------------------------------------------------------

    def _fetch_comments(self, page, html: str, max_comments: int = 20) -> List[str]:
        """게시글 페이지에서 댓글 수집

        1순위: 인라인 JSON (edge_media_to_comment)
        2순위: Playwright 로케이터로 렌더링된 DOM 파싱
        """
        # 1. 인라인 JSON에서 추출
        comments = self._comments_from_inline_json(html, max_comments)
        if comments:
            return comments

        # 2. DOM에서 직접 추출 (JS 렌더링 후)
        try:
            spans = page.locator('span[dir="auto"]').all()
            seen = set()
            is_first = True  # 첫 번째 span은 캡션이므로 스킵
            for span in spans:
                try:
                    text = span.inner_text().strip()
                    if not text or len(text) < 10:
                        continue
                    if text.startswith("©"):  # 푸터 스킵
                        continue
                    if is_first:  # 첫 번째 긴 텍스트 = 캡션 스킵
                        is_first = False
                        continue
                    if text not in seen:
                        seen.add(text)
                        comments.append(text)
                        if len(comments) >= max_comments:
                            break
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"DOM 댓글 추출 실패: {e}")

        return comments

    def _comments_from_inline_json(self, html: str, max_comments: int) -> List[str]:
        """페이지 인라인 JSON의 edge_media_to_comment에서 댓글 텍스트 추출"""
        comments = []
        pattern = re.compile(r'"edge_media_to_comment".*?"edges":\[(.*?)\]', re.DOTALL)
        match = pattern.search(html)
        if not match:
            return comments
        try:
            # 개별 node에서 "text" 필드 추출
            for text_match in re.finditer(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"', match.group(1)):
                text = text_match.group(1).replace("\\n", "\n").replace('\\"', '"')
                if text:
                    comments.append(text)
                    if len(comments) >= max_comments:
                        break
        except Exception as e:
            logger.debug(f"인라인 JSON 댓글 파싱 실패: {e}")
        return comments

    def _fetch_page(self, page, url: str) -> str:
        """URL 로드 후 HTML 반환. 에러 페이지 감지 시 예외 발생."""
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(1500)  # JS 렌더링 대기
        html = page.content()

        if "challenge" in page.url:
            raise RuntimeError(f"Instagram 챌린지 페이지 감지 (계정 확인 필요): {page.url}")
        if "Too Many Requests" in html or "429" in page.title():
            raise RuntimeError("Instagram 요청 제한(429) 감지 - 잠시 후 재시도 필요")
        if "로그인" in page.title() or "Login" in page.title():
            raise RuntimeError("Instagram 로그인 페이지로 리다이렉트 - 세션 만료")

        return html

    def _collect_post_urls(self, page, username: str, max_posts: int) -> List[str]:
        """프로필 페이지에서 게시글 URL 목록 수집 (스크롤로 추가 로드)"""
        profile_url = f"https://www.instagram.com/{username}/"
        page.goto(profile_url, wait_until="domcontentloaded", timeout=30_000)
        page.wait_for_timeout(2000)

        urls: List[str] = []
        seen: set = set()
        scroll_attempts = 0
        max_scrolls = max_posts // 12 + 3  # 한 화면에 약 12개

        while len(urls) < max_posts and scroll_attempts < max_scrolls:
            links = page.locator('a[href*="/p/"], a[href*="/reel/"]').all()
            for link in links:
                href = link.get_attribute("href")
                if href and ("/p/" in href or "/reel/" in href) and href not in seen:
                    seen.add(href)
                    full_url = (
                        f"https://www.instagram.com{href}"
                        if href.startswith("/")
                        else href
                    )
                    urls.append(full_url)
                    if len(urls) >= max_posts:
                        break

            if len(urls) >= max_posts:
                break

            # 스크롤 다운으로 추가 게시글 로드
            page.keyboard.press("End")
            page.wait_for_timeout(int(self.request_delay * 1000))
            scroll_attempts += 1

        return urls[:max_posts]

    def _parse_post(self, soup, url: str, username: str) -> Optional[RawPost]:
        """BeautifulSoup으로 게시글 페이지 파싱

        우선순위:
          1. <script type="application/ld+json"> — 가장 안정적
          2. 페이지 내 인라인 JSON                — fallback
          3. <meta> 태그                           — 최후 수단 (좋아요 수 없음)
        """
        post = self._parse_from_json_ld(soup, url, username)
        if post:
            return post

        post = self._parse_from_inline_json(soup, url, username)
        if post:
            return post

        return self._parse_from_meta(soup, url, username)

    def _parse_from_json_ld(self, soup, url: str, username: str) -> Optional[RawPost]:
        """<script type="application/ld+json"> 태그에서 파싱"""
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    data = data[0]

                caption = data.get("caption") or data.get("description") or ""
                hashtags = re.findall(r"#\w+", caption)
                date_str = data.get("uploadDate") or data.get("datePublished") or ""
                posted_at = _parse_datetime(date_str)

                interaction = data.get("interactionStatistic")
                if isinstance(interaction, list):
                    likes = _safe_int(interaction[0].get("userInteractionCount", 0))
                elif isinstance(interaction, dict):
                    likes = _safe_int(interaction.get("userInteractionCount", 0))
                else:
                    likes = 0

                return RawPost(
                    shortcode=_extract_shortcode(url),
                    post_url=url,
                    caption=caption,
                    hashtags=hashtags,
                    posted_at=posted_at,
                    likes=likes,
                    username=username,
                )
            except Exception:
                continue
        return None

    def _parse_from_inline_json(self, soup, url: str, username: str) -> Optional[RawPost]:
        """페이지 내 <script> 인라인 JSON에서 파싱"""
        for script in soup.find_all("script"):
            text = script.string or ""
            if "shortcode_media" not in text and "edge_media_to_caption" not in text:
                continue
            try:
                cap_match = re.search(r'"text":"(.*?)"', text)
                caption = cap_match.group(1).replace("\\n", "\n") if cap_match else ""

                ts_match = re.search(r'"taken_at_timestamp":(\d+)', text)
                posted_at = (
                    datetime.fromtimestamp(int(ts_match.group(1)), tz=timezone.utc)
                    if ts_match
                    else datetime.now(tz=timezone.utc)
                )

                likes_match = re.search(r'"edge_media_preview_like":\{"count":(\d+)', text)
                likes = int(likes_match.group(1)) if likes_match else 0

                return RawPost(
                    shortcode=_extract_shortcode(url),
                    post_url=url,
                    caption=caption,
                    hashtags=re.findall(r"#\w+", caption),
                    posted_at=posted_at,
                    likes=likes,
                    username=username,
                )
            except Exception:
                continue
        return None

    def _parse_from_meta(self, soup, url: str, username: str) -> Optional[RawPost]:
        """<meta> 태그에서 파싱. og:description 형식에서 likes/date 추출."""
        try:
            desc_tag = soup.find("meta", property="og:description")
            caption = desc_tag["content"] if desc_tag and desc_tag.get("content") else ""

            # og:description 형식: "93K likes, 467 comments - user - March 19, 2026: \"캡션\""
            likes = _parse_likes_from_description(caption)
            posted_at = _parse_date_from_description(caption) or datetime.now(tz=timezone.utc)

            return RawPost(
                shortcode=_extract_shortcode(url),
                post_url=url,
                caption=caption,
                hashtags=re.findall(r"#\w+", caption),
                posted_at=posted_at,
                likes=likes,
                username=username,
            )
        except Exception:
            return None


# ------------------------------------------------------------------
# 유틸 함수
# ------------------------------------------------------------------

def _parse_likes_from_description(description: str) -> int:
    """og:description에서 좋아요 수 추출. 예: '93K likes' → 93000, '9,424 likes' → 9424"""
    match = re.match(r'^([\d,.]+)(K?)\s+likes', description.strip())
    if not match:
        return 0
    num_str = match.group(1).replace(",", "")
    try:
        num = float(num_str)
        return int(num * 1000) if match.group(2) == "K" else int(num)
    except ValueError:
        return 0


def _parse_date_from_description(description: str) -> Optional[datetime]:
    """og:description에서 날짜 추출. 예: 'March 19, 2026' → datetime(2026, 3, 19)"""
    match = re.search(r"-\s+([A-Z][a-z]+ \d{1,2}, \d{4})\s*:", description)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%B %d, %Y").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _extract_shortcode(url: str) -> str:
    """URL에서 shortcode 추출. 예: .../p/ABC123/ → ABC123"""
    match = re.search(r"/p/([A-Za-z0-9_-]+)/?", url)
    return match.group(1) if match else url


def _parse_datetime(date_str: str) -> datetime:
    """ISO 8601 문자열을 datetime으로 변환"""
    if not date_str:
        return datetime.now(tz=timezone.utc)
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except Exception:
        return datetime.now(tz=timezone.utc)


def _safe_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

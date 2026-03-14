"""Instagram 게시글 스크래퍼 (instaloader 기반)

사용법:
    scraper = InstagramScraper()
    posts = scraper.fetch_posts("target_username", max_posts=50)

세션 파일 사용 (차단 방지):
    # 최초 1회: 로그인 후 세션 저장
    scraper = InstagramScraper(login_username="id", login_password="pw")
    scraper.save_session()

    # 이후: 세션 파일로 바로 인증 (비밀번호 불필요)
    scraper = InstagramScraper(login_username="id")
    posts = scraper.fetch_posts("target_username")
"""

import time
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

SESSION_DIR = Path(__file__).parent.parent.parent.parent / ".instagram_sessions"


@dataclass
class RawPost:
    """스크래핑한 게시글 원본 데이터 (AI 분류 전 단계)"""

    shortcode: str          # 게시글 고유 코드 (URL의 /p/{shortcode}/)
    post_url: str           # 게시글 전체 URL
    caption: str            # 게시글 본문
    hashtags: List[str]     # 해시태그 리스트 (예: ["#광고", "#뷰티"])
    posted_at: datetime     # 게시글 작성 시각
    likes: int              # 좋아요 수
    username: str           # 계정명


class InstagramScraper:
    """instaloader를 사용해 공개 Instagram 계정의 게시글을 수집하는 스크래퍼"""

    def __init__(
        self,
        request_delay: float = 2.0,             # 게시글 간 딜레이 (초) - 차단 방지
        login_username: Optional[str] = None,   # 로그인 계정 (선택)
        login_password: Optional[str] = None,   # 로그인 비밀번호 (선택, 세션 파일 없을 때만 필요)
    ):
        self.request_delay = request_delay
        self._login_username = login_username
        self._login_password = login_password
        self._loader = None  # Lazy initialization (fetch_posts 호출 시 생성)

    def _session_file(self) -> Optional[Path]:
        """세션 파일 경로 반환. login_username 없으면 None."""
        if not self._login_username:
            return None
        return SESSION_DIR / f"{self._login_username}.session"

    def save_session(self) -> None:
        """현재 로그인 세션을 파일로 저장 (최초 1회 실행)"""
        loader = self._get_loader()
        session_file = self._session_file()
        if session_file is None:
            raise ValueError("login_username이 없어 세션을 저장할 수 없습니다.")
        SESSION_DIR.mkdir(exist_ok=True)
        loader.save_session_to_file(str(session_file))
        logger.info(f"세션 저장 완료: {session_file}")

    def _get_loader(self):
        """instaloader 인스턴스 생성 (처음 호출 시 한 번만 실행)

        인증 순서:
          1. 세션 파일이 있으면 로드 (비밀번호 불필요, 차단 위험 낮음)
          2. 세션 파일 없고 비밀번호 있으면 로그인 후 세션 자동 저장
          3. 둘 다 없으면 비로그인으로 진행
        """
        if self._loader is not None:
            return self._loader

        try:
            import instaloader
        except ImportError:
            raise ImportError(
                "instaloader 패키지가 없습니다. "
                "다음 명령으로 설치하세요: uv pip install instaloader"
            )

        loader = instaloader.Instaloader(
            download_pictures=False,
            download_videos=False,
            download_comments=False,
            save_metadata=False,
            quiet=True,
        )

        session_file = self._session_file()

        if session_file and session_file.exists():
            # 1. 세션 파일 로드
            try:
                loader.load_session_from_file(self._login_username, str(session_file))
                logger.info(f"세션 파일로 로그인: {session_file}")
            except Exception as e:
                logger.warning(f"세션 파일 로드 실패, 비밀번호로 재시도: {e}")
                self._login_with_password(loader, session_file)
        elif self._login_username and self._login_password:
            # 2. 비밀번호 로그인 후 세션 저장
            self._login_with_password(loader, session_file)

        self._loader = loader
        return loader

    def _login_with_password(self, loader, session_file: Optional[Path]) -> None:
        """비밀번호로 로그인하고 세션 파일 저장"""
        try:
            loader.login(self._login_username, self._login_password)
            logger.info(f"Instagram 로그인 성공: {self._login_username}")
            if session_file:
                SESSION_DIR.mkdir(exist_ok=True)
                loader.save_session_to_file(str(session_file))
                logger.info(f"세션 저장 완료: {session_file}")
        except Exception as e:
            logger.warning(f"로그인 실패, 비로그인으로 계속: {e}")

    def fetch_posts(self, username: str, max_posts: int = 50) -> List[RawPost]:
        """특정 계정의 게시글을 최신순으로 수집

        Args:
            username:  Instagram 계정명 (@ 없이)
            max_posts: 최대 수집 게시글 수 (기본 50개)

        Returns:
            RawPost 리스트 (최신순)
        """
        import instaloader

        loader = self._get_loader()
        raw_posts = []

        try:
            profile = instaloader.Profile.from_username(loader.context, username)
            logger.info(f"계정 로드 완료: @{username} (게시글 {profile.mediacount}개)")
        except Exception as e:
            raise ValueError(f"계정을 찾을 수 없습니다: @{username} ({e})")

        for i, post in enumerate(profile.get_posts()):
            if i >= max_posts:
                break

            try:
                raw_posts.append(RawPost(
                    shortcode=post.shortcode,
                    post_url=f"https://www.instagram.com/p/{post.shortcode}/",
                    caption=post.caption or "",
                    hashtags=[f"#{tag}" for tag in post.caption_hashtags],
                    posted_at=post.date_utc,
                    likes=post.likes,
                    username=username,
                ))
            except Exception as e:
                logger.warning(f"게시글 파싱 실패 (건너뜀): {e}")
                continue

            # 요청 간 딜레이 - Instagram 차단 방지
            if i < max_posts - 1:
                time.sleep(self.request_delay)

        logger.info(f"수집 완료: @{username} → {len(raw_posts)}개 게시글")
        return raw_posts

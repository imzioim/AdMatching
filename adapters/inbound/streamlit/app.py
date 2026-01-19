import streamlit as st
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from infrastructure.container import Container


def main():
    """Streamlit 앱 메인 함수"""
    st.set_page_config(
        page_title="인플루언서 매칭 플랫폼",
        page_icon="🤝",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # 의존성 주입 컨테이너 초기화
    container = Container.get_instance()

    # 사이드바 네비게이션
    st.sidebar.title("🤝 인플루언서 매칭")
    st.sidebar.markdown("---")

    page = st.sidebar.radio(
        "메뉴",
        ["🏠 홈", "👤 인플루언서 관리", "🏢 광고주 관리", "📢 캠페인 관리", "🤖 AI 매칭"],
    )

    st.sidebar.markdown("---")

    # LLM 설정 상태 표시
    st.sidebar.markdown("### ⚙️ 설정 상태")
    settings = container.settings

    if settings.openai_api_key:
        st.sidebar.success("✅ OpenAI API 설정됨")
    else:
        st.sidebar.warning("⚠️ OpenAI API 미설정")

    if settings.anthropic_api_key:
        st.sidebar.success("✅ Anthropic API 설정됨")
    else:
        st.sidebar.warning("⚠️ Anthropic API 미설정")

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        """
        ### 📖 사용법
        1. 인플루언서 등록
        2. 광고주 등록
        3. 캠페인 생성
        4. AI 매칭 실행
        """
    )

    # 페이지 라우팅
    if page == "🏠 홈":
        from adapters.inbound.streamlit.pages.home import render_home

        render_home(container)

    elif page == "👤 인플루언서 관리":
        from adapters.inbound.streamlit.pages.influencer_management import (
            render_influencer_page,
        )

        render_influencer_page(container)

    elif page == "🏢 광고주 관리":
        from adapters.inbound.streamlit.pages.advertiser_management import (
            render_advertiser_page,
        )

        render_advertiser_page(container)

    elif page == "📢 캠페인 관리":
        from adapters.inbound.streamlit.pages.campaign_management import (
            render_campaign_page,
        )

        render_campaign_page(container)

    elif page == "🤖 AI 매칭":
        from adapters.inbound.streamlit.pages.matching import render_matching_page

        render_matching_page(container)


if __name__ == "__main__":
    main()

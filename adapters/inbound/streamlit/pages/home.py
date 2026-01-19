import streamlit as st
from infrastructure.container import Container


def render_home(container: Container) -> None:
    """홈 페이지 렌더링"""
    st.title("인플루언서 매칭 플랫폼")
    st.markdown("AI 기반 인플루언서-광고주 최적 매칭 서비스")

    st.markdown("---")

    # 통계 카드
    col1, col2, col3, col4 = st.columns(4)

    influencer_service = container.influencer_service()
    advertiser_service = container.advertiser_service()
    campaign_service = container.campaign_service()

    with col1:
        count = influencer_service.get_influencer_count()
        st.metric("등록된 인플루언서", f"{count}명")

    with col2:
        count = advertiser_service.get_advertiser_count()
        st.metric("등록된 광고주", f"{count}개")

    with col3:
        count = campaign_service.get_campaign_count()
        st.metric("전체 캠페인", f"{count}개")

    with col4:
        campaigns = campaign_service.get_active_campaigns()
        st.metric("활성 캠페인", f"{len(campaigns)}개")

    st.markdown("---")

    # 최근 인플루언서
    st.subheader("최근 등록된 인플루언서")
    influencers = influencer_service.get_all_influencers(limit=5)

    if influencers:
        for inf in influencers:
            with st.expander(f"{inf.name} - {inf.total_followers:,}명"):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**이메일:** {inf.email}")
                    st.write(f"**카테고리:** {', '.join(inf.categories)}")
                with col2:
                    st.write(f"**기본 단가:** {inf.base_price:,.0f}원")
                    st.write(f"**주력 플랫폼:** {inf.primary_platform}")
    else:
        st.info("등록된 인플루언서가 없습니다.")

    # 활성 캠페인
    st.subheader("활성 캠페인")
    if campaigns:
        for camp in campaigns[:5]:
            with st.expander(f"{camp.name}"):
                st.write(f"**설명:** {camp.description[:200]}...")
                st.write(f"**타겟 카테고리:** {', '.join(camp.target_categories)}")
                st.write(f"**예산:** {camp.budget_per_influencer:,.0f}원/인플루언서")
    else:
        st.info("활성화된 캠페인이 없습니다.")

    st.markdown("---")

    # 사용 안내
    st.subheader("시작하기")
    st.markdown(
        """
        1. **인플루언서 관리**: 인플루언서를 등록하고 관리합니다.
        2. **광고주 관리**: 광고주 정보를 등록합니다.
        3. **캠페인 관리**: 광고주별 캠페인을 생성합니다.
        4. **AI 매칭**: AI가 캠페인에 적합한 인플루언서를 추천합니다.
        """
    )

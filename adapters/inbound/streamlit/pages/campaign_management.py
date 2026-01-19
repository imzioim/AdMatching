import streamlit as st
from uuid import UUID
from infrastructure.container import Container
from adapters.inbound.streamlit.components.forms import campaign_form
from application.dto.campaign_dto import CreateCampaignDTO


def render_campaign_page(container: Container) -> None:
    """캠페인 관리 페이지 렌더링"""
    st.title("캠페인 관리")

    campaign_service = container.campaign_service()
    advertiser_service = container.advertiser_service()

    # 탭 구성
    tab1, tab2 = st.tabs(["목록", "등록"])

    with tab1:
        render_campaign_list(campaign_service)

    with tab2:
        render_campaign_create(campaign_service, advertiser_service)


def render_campaign_list(service) -> None:
    """캠페인 목록"""
    st.subheader("캠페인 목록")

    # 필터
    show_active_only = st.checkbox("활성 캠페인만 보기", value=True)

    if show_active_only:
        campaigns = service.get_active_campaigns()
    else:
        campaigns = service.get_all_campaigns()

    if not campaigns:
        st.info("등록된 캠페인이 없습니다.")
        return

    for camp in campaigns:
        status_icon = "🟢" if camp.is_active else "🔴"
        with st.expander(f"{status_icon} {camp.name} | {', '.join(camp.target_categories)}"):
            col1, col2 = st.columns([3, 1])

            with col1:
                st.write(f"**설명:** {camp.description}")
                st.write(f"**타겟 카테고리:** {', '.join(camp.target_categories)}")
                st.write(f"**타겟 플랫폼:** {', '.join(camp.target_platforms)}")
                st.write(f"**인플루언서당 예산:** {camp.budget_per_influencer:,.0f}원")
                st.write(f"**총 예산:** {camp.total_budget:,.0f}원")
                st.write(f"**팔로워 범위:** {camp.follower_range_display}")
                if camp.min_engagement_rate:
                    st.write(f"**최소 참여율:** {camp.min_engagement_rate * 100:.1f}%")
                st.write(f"**최대 인플루언서:** {camp.max_influencers}명")

            with col2:
                if st.button("삭제", key=f"del_camp_{camp.id}"):
                    service.delete_campaign(UUID(camp.id))
                    st.success(f"캠페인 '{camp.name}' 삭제됨")
                    st.rerun()


def render_campaign_create(campaign_service, advertiser_service) -> None:
    """캠페인 등록"""
    st.subheader("캠페인 등록")

    # 광고주 목록 가져오기
    advertisers = advertiser_service.get_all_advertisers()
    advertiser_list = [
        {"id": a.id, "company_name": a.company_name} for a in advertisers
    ]

    result = campaign_form(advertisers=advertiser_list, key_prefix="create")

    if result:
        try:
            dto = CreateCampaignDTO(
                advertiser_id=result["advertiser_id"],
                name=result["name"],
                description=result["description"],
                target_categories=result["target_categories"],
                target_platforms=result["target_platforms"],
                budget_per_influencer=result["budget_per_influencer"],
                total_budget=result["total_budget"],
                min_followers=result["min_followers"],
                max_followers=result["max_followers"],
                min_engagement_rate=result["min_engagement_rate"],
                max_influencers=result["max_influencers"],
            )
            created = campaign_service.create_campaign(dto)
            st.success(f"캠페인 '{created.name}'이(가) 등록되었습니다!")
        except Exception as e:
            st.error(f"등록 실패: {str(e)}")

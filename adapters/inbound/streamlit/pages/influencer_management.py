import streamlit as st
from uuid import UUID
from infrastructure.container import Container
from adapters.inbound.streamlit.components.forms import influencer_form
from application.dto.influencer_dto import CreateInfluencerDTO, UpdateInfluencerDTO


def render_influencer_page(container: Container) -> None:
    """인플루언서 관리 페이지 렌더링"""
    st.title("인플루언서 관리")

    influencer_service = container.influencer_service()

    # 탭 구성
    tab1, tab2, tab3 = st.tabs(["목록", "등록", "검색"])

    with tab1:
        render_influencer_list(influencer_service)

    with tab2:
        render_influencer_create(influencer_service)

    with tab3:
        render_influencer_search(influencer_service)


def render_influencer_list(service) -> None:
    """인플루언서 목록"""
    st.subheader("인플루언서 목록")

    # 필터
    col1, col2, col3 = st.columns(3)
    with col1:
        category_filter = st.text_input("카테고리 필터", placeholder="뷰티")
    with col2:
        platform_filter = st.selectbox(
            "플랫폼 필터",
            options=["전체", "instagram", "youtube", "tiktok", "blog", "twitter"],
        )
    with col3:
        follower_range = st.select_slider(
            "팔로워 범위",
            options=["전체", "1K-10K", "10K-100K", "100K-1M", "1M+"],
        )

    # 필터 적용
    filters = {}
    if category_filter:
        filters["category"] = category_filter
    if platform_filter != "전체":
        filters["platform"] = platform_filter
    if follower_range != "전체":
        ranges = {
            "1K-10K": (1000, 10000),
            "10K-100K": (10000, 100000),
            "100K-1M": (100000, 1000000),
            "1M+": (1000000, None),
        }
        min_f, max_f = ranges[follower_range]
        filters["min_followers"] = min_f
        if max_f:
            filters["max_followers"] = max_f

    influencers = service.get_all_influencers(
        category=filters.get("category"),
        platform=filters.get("platform"),
        min_followers=filters.get("min_followers"),
        max_followers=filters.get("max_followers"),
    )

    if not influencers:
        st.info("등록된 인플루언서가 없습니다.")
        return

    for inf in influencers:
        with st.expander(f"{inf.name} | {inf.total_followers:,}명 | {', '.join(inf.categories)}"):
            col1, col2 = st.columns([3, 1])

            with col1:
                st.write(f"**이메일:** {inf.email}")
                st.write(f"**카테고리:** {', '.join(inf.categories)}")
                st.write(f"**플랫폼:** {', '.join([f'{k}: {v:,}명' for k, v in inf.platforms.items()])}")
                st.write(f"**기본 단가:** {inf.base_price:,.0f}원")
                if inf.engagement_rate:
                    st.write(f"**참여율:** {inf.engagement_rate * 100:.1f}%")
                if inf.description:
                    st.write(f"**소개:** {inf.description}")

            with col2:
                if st.button("삭제", key=f"del_{inf.id}"):
                    service.delete_influencer(UUID(inf.id))
                    st.success(f"{inf.name} 삭제됨")
                    st.rerun()


def render_influencer_create(service) -> None:
    """인플루언서 등록"""
    st.subheader("인플루언서 등록")

    result = influencer_form(key_prefix="create")

    if result:
        try:
            dto = CreateInfluencerDTO(
                name=result["name"],
                email=result["email"],
                categories=result["categories"],
                platforms=result["platforms"],
                base_price=result["base_price"],
                description=result["description"],
                engagement_rate=result["engagement_rate"],
            )
            created = service.create_influencer(dto)
            st.success(f"인플루언서 '{created.name}'이(가) 등록되었습니다!")
        except Exception as e:
            st.error(f"등록 실패: {str(e)}")


def render_influencer_search(service) -> None:
    """인플루언서 검색"""
    st.subheader("인플루언서 검색")

    query = st.text_input("검색어", placeholder="이름 또는 소개 내용 검색")

    if query:
        results = service.search_influencers(query)

        if results:
            st.write(f"**{len(results)}개의 결과**")
            for inf in results:
                with st.expander(f"{inf.name} | {inf.total_followers:,}명"):
                    st.write(f"**이메일:** {inf.email}")
                    st.write(f"**카테고리:** {', '.join(inf.categories)}")
                    st.write(f"**기본 단가:** {inf.base_price:,.0f}원")
        else:
            st.info("검색 결과가 없습니다.")

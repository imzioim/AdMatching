import streamlit as st
from uuid import UUID
from infrastructure.container import Container
from adapters.inbound.streamlit.components.cards import match_result_card


def render_matching_page(container: Container) -> None:
    """AI 매칭 페이지 렌더링"""
    st.title("AI 인플루언서 매칭")

    campaign_service = container.campaign_service()

    # 탭 구성
    tab1, tab2 = st.tabs(["캠페인 매칭", "매칭 히스토리"])

    with tab1:
        render_campaign_matching(container, campaign_service)

    with tab2:
        render_match_history(container, campaign_service)


def render_campaign_matching(container: Container, campaign_service) -> None:
    """캠페인 매칭"""
    st.subheader("캠페인에 적합한 인플루언서 찾기")

    # 활성 캠페인 목록
    campaigns = campaign_service.get_active_campaigns()

    if not campaigns:
        st.warning("활성화된 캠페인이 없습니다. 먼저 캠페인을 생성해주세요.")
        return

    # 캠페인 선택
    campaign_options = {c.name: c.id for c in campaigns}
    selected_campaign_name = st.selectbox(
        "캠페인 선택",
        options=list(campaign_options.keys()),
    )

    # 선택된 캠페인 정보 표시
    selected_campaign = next(
        (c for c in campaigns if c.name == selected_campaign_name), None
    )
    if selected_campaign:
        with st.expander("캠페인 상세 정보", expanded=False):
            st.write(f"**설명:** {selected_campaign.description}")
            st.write(f"**타겟 카테고리:** {', '.join(selected_campaign.target_categories)}")
            st.write(f"**타겟 플랫폼:** {', '.join(selected_campaign.target_platforms)}")
            st.write(f"**인플루언서당 예산:** {selected_campaign.budget_per_influencer:,.0f}원")
            st.write(f"**팔로워 범위:** {selected_campaign.follower_range_display}")

    # 매칭 옵션
    col1, col2 = st.columns(2)
    with col1:
        max_results = st.slider("추천 인원 수", min_value=3, max_value=20, value=10)
    with col2:
        llm_provider = st.selectbox(
            "AI 모델",
            ["OpenAI GPT-4", "Anthropic Claude"],
            help="매칭 분석에 사용할 AI 모델을 선택하세요.",
        )

    # 매칭 실행
    if st.button("AI 매칭 시작", type="primary", use_container_width=True):
        campaign_id = UUID(campaign_options[selected_campaign_name])

        # LLM 설정 확인
        settings = container.settings
        if llm_provider == "OpenAI GPT-4":
            if not settings.openai_api_key:
                st.error("OpenAI API 키가 설정되지 않았습니다. .env 파일을 확인해주세요.")
                return
            container.set_llm_provider("openai", settings.openai_api_key)
        else:
            if not settings.anthropic_api_key:
                st.error("Anthropic API 키가 설정되지 않았습니다. .env 파일을 확인해주세요.")
                return
            container.set_llm_provider("anthropic", settings.anthropic_api_key)

        with st.spinner("AI가 최적의 인플루언서를 찾고 있습니다..."):
            try:
                matching_service = container.matching_service()
                results = matching_service.find_matches_for_campaign(
                    campaign_id=campaign_id,
                    max_results=max_results,
                )

                if results:
                    st.success(f"{len(results)}명의 인플루언서를 추천합니다!")

                    # 결과 표시
                    for i, result in enumerate(results, 1):
                        st.markdown(f"### #{i} 순위")
                        match_result_card(
                            result.to_dict(),
                            on_accept=lambda mid: accept_match(container, mid),
                            on_reject=lambda mid: reject_match(container, mid),
                        )
                else:
                    st.warning("조건에 맞는 인플루언서를 찾지 못했습니다.")

            except Exception as e:
                st.error(f"매칭 중 오류가 발생했습니다: {str(e)}")


def render_match_history(container: Container, campaign_service) -> None:
    """매칭 히스토리"""
    st.subheader("매칭 히스토리")

    # 캠페인 선택
    campaigns = campaign_service.get_all_campaigns()

    if not campaigns:
        st.info("등록된 캠페인이 없습니다.")
        return

    campaign_options = {"전체": None}
    campaign_options.update({c.name: c.id for c in campaigns})

    selected = st.selectbox("캠페인 필터", options=list(campaign_options.keys()))

    campaign_id = campaign_options[selected]

    if campaign_id:
        try:
            matching_service = container.matching_service()
            results = matching_service.get_match_history(campaign_id=UUID(campaign_id))

            if results:
                st.write(f"**총 {len(results)}개의 매칭 결과**")

                # 상태별 필터
                status_filter = st.multiselect(
                    "상태 필터",
                    options=["pending", "accepted", "rejected"],
                    default=["pending", "accepted", "rejected"],
                )

                filtered_results = [
                    r for r in results if r.status in status_filter
                ]

                for result in filtered_results:
                    status_icon = {
                        "pending": "⏳",
                        "accepted": "✅",
                        "rejected": "❌",
                    }.get(result.status, "")

                    with st.expander(
                        f"{status_icon} {result.influencer_name} | 점수: {result.total_score:.1f}"
                    ):
                        match_result_card(
                            result.to_dict(),
                            on_accept=lambda mid: accept_match(container, mid),
                            on_reject=lambda mid: reject_match(container, mid),
                        )
            else:
                st.info("매칭 히스토리가 없습니다.")

        except Exception as e:
            st.error(f"히스토리 조회 중 오류: {str(e)}")
    else:
        st.info("캠페인을 선택해주세요.")


def accept_match(container: Container, match_id: str) -> None:
    """매칭 수락"""
    try:
        matching_service = container.matching_service()
        matching_service.accept_match(UUID(match_id))
        st.success("매칭이 수락되었습니다!")
        st.rerun()
    except Exception as e:
        st.error(f"수락 실패: {str(e)}")


def reject_match(container: Container, match_id: str) -> None:
    """매칭 거절"""
    try:
        matching_service = container.matching_service()
        matching_service.reject_match(UUID(match_id))
        st.info("매칭이 거절되었습니다.")
        st.rerun()
    except Exception as e:
        st.error(f"거절 실패: {str(e)}")

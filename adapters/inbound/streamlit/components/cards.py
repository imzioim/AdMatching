import streamlit as st
from typing import Dict, List


def influencer_card(influencer: Dict) -> None:
    """인플루언서 카드 컴포넌트"""
    with st.container():
        st.markdown(
            f"""
            <div style="padding: 1rem; border: 1px solid #ddd; border-radius: 8px; margin-bottom: 1rem;">
                <h4>{influencer['name']}</h4>
                <p><strong>이메일:</strong> {influencer['email']}</p>
                <p><strong>카테고리:</strong> {', '.join(influencer['categories'])}</p>
                <p><strong>총 팔로워:</strong> {influencer['total_followers']:,}명</p>
                <p><strong>주력 플랫폼:</strong> {influencer['primary_platform']} ({influencer['primary_platform_followers']:,}명)</p>
                <p><strong>기본 단가:</strong> {influencer['base_price']:,.0f}원</p>
                {f"<p><strong>참여율:</strong> {influencer['engagement_rate']*100:.1f}%</p>" if influencer.get('engagement_rate') else ""}
            </div>
            """,
            unsafe_allow_html=True,
        )


def advertiser_card(advertiser: Dict) -> None:
    """광고주 카드 컴포넌트"""
    with st.container():
        st.markdown(
            f"""
            <div style="padding: 1rem; border: 1px solid #ddd; border-radius: 8px; margin-bottom: 1rem;">
                <h4>{advertiser['company_name']}</h4>
                <p><strong>담당자:</strong> {advertiser['contact_name']}</p>
                <p><strong>이메일:</strong> {advertiser['email']}</p>
                <p><strong>산업군:</strong> {advertiser['industry']}</p>
                <p><strong>총 예산:</strong> {advertiser['total_budget']:,.0f}원</p>
                {f"<p><strong>웹사이트:</strong> {advertiser['website']}</p>" if advertiser.get('website') else ""}
            </div>
            """,
            unsafe_allow_html=True,
        )


def campaign_card(campaign: Dict) -> None:
    """캠페인 카드 컴포넌트"""
    with st.container():
        st.markdown(
            f"""
            <div style="padding: 1rem; border: 1px solid #ddd; border-radius: 8px; margin-bottom: 1rem;">
                <h4>{campaign['name']}</h4>
                <p><strong>설명:</strong> {campaign['description'][:100]}...</p>
                <p><strong>타겟 카테고리:</strong> {', '.join(campaign['target_categories'])}</p>
                <p><strong>타겟 플랫폼:</strong> {', '.join(campaign['target_platforms'])}</p>
                <p><strong>인플루언서당 예산:</strong> {campaign['budget_per_influencer']:,.0f}원</p>
                <p><strong>총 예산:</strong> {campaign['total_budget']:,.0f}원</p>
                <p><strong>팔로워 범위:</strong> {campaign['follower_range_display']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def match_result_card(result: Dict, on_accept=None, on_reject=None) -> None:
    """매칭 결과 카드 컴포넌트"""
    with st.container():
        col1, col2 = st.columns([3, 1])

        with col1:
            st.markdown(f"### {result['influencer_name']}")
            st.markdown(f"**총점: {result['total_score']:.1f}점**")

            # 추천 이유
            st.markdown("#### 추천 이유")
            st.info(result["llm_recommendation"])

            # 상세 분석
            with st.expander("상세 분석 보기"):
                st.markdown(result["llm_analysis"])

                st.markdown("**강점**")
                for strength in result["strengths"]:
                    st.markdown(f"- {strength}")

                st.markdown("**고려사항**")
                for consideration in result["considerations"]:
                    st.markdown(f"- {consideration}")

        with col2:
            # 점수 상세
            st.markdown("#### 점수 상세")

            scores = [
                ("카테고리", result["category_score"]),
                ("예산", result["budget_score"]),
                ("팔로워", result["follower_score"]),
                ("참여율", result["engagement_score"]),
                ("플랫폼", result["platform_score"]),
            ]

            for label, score in scores:
                st.progress(score / 100, text=f"{label}: {score:.0f}")

            # 인플루언서 정보
            st.markdown("---")
            st.markdown(f"**팔로워:** {result['influencer_total_followers']:,}명")
            st.markdown(f"**단가:** {result['influencer_base_price']:,.0f}원")
            st.markdown(f"**카테고리:** {', '.join(result['influencer_categories'])}")

            # 상태에 따른 버튼
            if result["status"] == "pending":
                st.markdown("---")
                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("수락", key=f"accept_{result['id']}", use_container_width=True):
                        if on_accept:
                            on_accept(result["id"])
                with col_b:
                    if st.button("거절", key=f"reject_{result['id']}", use_container_width=True):
                        if on_reject:
                            on_reject(result["id"])
            elif result["status"] == "accepted":
                st.success("수락됨")
            elif result["status"] == "rejected":
                st.error("거절됨")

        st.markdown("---")


def stat_card(title: str, value: str, delta: str = None) -> None:
    """통계 카드 컴포넌트"""
    st.metric(label=title, value=value, delta=delta)

import streamlit as st
from typing import Dict, List, Optional
from domain.enums.platform_type import PlatformType


def influencer_form(
    key_prefix: str = "create",
    initial_data: Optional[Dict] = None,
) -> Optional[Dict]:
    """인플루언서 입력 폼"""
    initial = initial_data or {}

    with st.form(f"{key_prefix}_influencer_form"):
        col1, col2 = st.columns(2)

        with col1:
            name = st.text_input(
                "이름 *",
                value=initial.get("name", ""),
                placeholder="인플루언서 이름",
            )
            email = st.text_input(
                "이메일 *",
                value=initial.get("email", ""),
                placeholder="email@example.com",
            )
            categories = st.text_input(
                "카테고리 * (쉼표로 구분)",
                value=", ".join(initial.get("categories", [])),
                placeholder="뷰티, 패션, 라이프스타일",
            )

        with col2:
            base_price = st.number_input(
                "기본 단가 (원) *",
                min_value=0,
                value=int(initial.get("base_price", 0)),
                step=10000,
            )
            engagement_rate = st.number_input(
                "참여율 (%)",
                min_value=0.0,
                max_value=100.0,
                value=float(initial.get("engagement_rate", 0) or 0) * 100,
                step=0.1,
            )

        st.markdown("### 플랫폼별 팔로워 수")
        platform_cols = st.columns(len(PlatformType))
        platforms = {}

        initial_platforms = initial.get("platforms", {})
        for i, platform in enumerate(PlatformType):
            with platform_cols[i]:
                count = st.number_input(
                    platform.value.capitalize(),
                    min_value=0,
                    value=initial_platforms.get(platform.value, 0),
                    step=1000,
                    key=f"{key_prefix}_{platform.value}",
                )
                if count > 0:
                    platforms[platform.value] = count

        description = st.text_area(
            "소개",
            value=initial.get("description", ""),
            placeholder="인플루언서 소개를 입력하세요",
        )

        submitted = st.form_submit_button(
            "등록" if key_prefix == "create" else "수정",
            use_container_width=True,
        )

        if submitted:
            if not name or not email or not categories or not platforms:
                st.error("필수 항목을 모두 입력해주세요.")
                return None

            return {
                "name": name,
                "email": email,
                "categories": [c.strip() for c in categories.split(",") if c.strip()],
                "platforms": platforms,
                "base_price": base_price,
                "engagement_rate": engagement_rate / 100 if engagement_rate else None,
                "description": description if description else None,
            }

    return None


def advertiser_form(
    key_prefix: str = "create",
    initial_data: Optional[Dict] = None,
) -> Optional[Dict]:
    """광고주 입력 폼"""
    initial = initial_data or {}

    with st.form(f"{key_prefix}_advertiser_form"):
        col1, col2 = st.columns(2)

        with col1:
            company_name = st.text_input(
                "회사명 *",
                value=initial.get("company_name", ""),
                placeholder="회사명",
            )
            contact_name = st.text_input(
                "담당자명 *",
                value=initial.get("contact_name", ""),
                placeholder="담당자 이름",
            )
            email = st.text_input(
                "이메일 *",
                value=initial.get("email", ""),
                placeholder="email@example.com",
            )

        with col2:
            industry = st.text_input(
                "산업군 *",
                value=initial.get("industry", ""),
                placeholder="화장품, IT, 식품 등",
            )
            total_budget = st.number_input(
                "총 예산 (원) *",
                min_value=0,
                value=int(initial.get("total_budget", 0)),
                step=100000,
            )
            website = st.text_input(
                "웹사이트",
                value=initial.get("website", ""),
                placeholder="https://example.com",
            )

        description = st.text_area(
            "회사 소개",
            value=initial.get("description", ""),
            placeholder="회사 소개를 입력하세요",
        )

        submitted = st.form_submit_button(
            "등록" if key_prefix == "create" else "수정",
            use_container_width=True,
        )

        if submitted:
            if not company_name or not contact_name or not email or not industry:
                st.error("필수 항목을 모두 입력해주세요.")
                return None

            return {
                "company_name": company_name,
                "contact_name": contact_name,
                "email": email,
                "industry": industry,
                "total_budget": total_budget,
                "website": website if website else None,
                "description": description if description else None,
            }

    return None


def campaign_form(
    advertisers: List[Dict],
    key_prefix: str = "create",
    initial_data: Optional[Dict] = None,
) -> Optional[Dict]:
    """캠페인 입력 폼"""
    initial = initial_data or {}

    if not advertisers:
        st.warning("먼저 광고주를 등록해주세요.")
        return None

    with st.form(f"{key_prefix}_campaign_form"):
        # 광고주 선택
        advertiser_options = {a["company_name"]: a["id"] for a in advertisers}
        selected_advertiser = st.selectbox(
            "광고주 선택 *",
            options=list(advertiser_options.keys()),
        )

        col1, col2 = st.columns(2)

        with col1:
            name = st.text_input(
                "캠페인명 *",
                value=initial.get("name", ""),
                placeholder="캠페인 이름",
            )
            target_categories = st.text_input(
                "타겟 카테고리 * (쉼표로 구분)",
                value=", ".join(initial.get("target_categories", [])),
                placeholder="뷰티, 패션",
            )
            budget_per_influencer = st.number_input(
                "인플루언서당 예산 (원) *",
                min_value=0,
                value=int(initial.get("budget_per_influencer", 0)),
                step=10000,
            )

        with col2:
            total_budget = st.number_input(
                "총 예산 (원) *",
                min_value=0,
                value=int(initial.get("total_budget", 0)),
                step=100000,
            )
            max_influencers = st.number_input(
                "최대 인플루언서 수",
                min_value=1,
                max_value=100,
                value=initial.get("max_influencers", 10),
            )

        # 플랫폼 선택
        st.markdown("### 타겟 플랫폼")
        initial_platforms = initial.get("target_platforms", [])
        target_platforms = st.multiselect(
            "플랫폼 선택 *",
            options=[p.value for p in PlatformType],
            default=initial_platforms,
        )

        # 팔로워 범위
        st.markdown("### 타겟 팔로워 범위")
        fcol1, fcol2 = st.columns(2)
        with fcol1:
            min_followers = st.number_input(
                "최소 팔로워",
                min_value=0,
                value=initial.get("min_followers", 1000),
                step=1000,
            )
        with fcol2:
            max_followers = st.number_input(
                "최대 팔로워 (0 = 무제한)",
                min_value=0,
                value=initial.get("max_followers", 0) or 0,
                step=10000,
            )

        # 참여율
        min_engagement_rate = st.number_input(
            "최소 참여율 (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(initial.get("min_engagement_rate", 0) or 0) * 100,
            step=0.1,
        )

        description = st.text_area(
            "캠페인 설명 *",
            value=initial.get("description", ""),
            placeholder="캠페인에 대한 설명을 입력하세요",
        )

        submitted = st.form_submit_button(
            "등록" if key_prefix == "create" else "수정",
            use_container_width=True,
        )

        if submitted:
            if not name or not target_categories or not target_platforms or not description:
                st.error("필수 항목을 모두 입력해주세요.")
                return None

            return {
                "advertiser_id": advertiser_options[selected_advertiser],
                "name": name,
                "description": description,
                "target_categories": [
                    c.strip() for c in target_categories.split(",") if c.strip()
                ],
                "target_platforms": target_platforms,
                "budget_per_influencer": budget_per_influencer,
                "total_budget": total_budget,
                "min_followers": min_followers,
                "max_followers": max_followers if max_followers > 0 else None,
                "min_engagement_rate": (
                    min_engagement_rate / 100 if min_engagement_rate else None
                ),
                "max_influencers": max_influencers,
            }

    return None

from dataclasses import dataclass


@dataclass
class TestCase:
    id: int
    name: str
    ad_concept: str
    ad_item: str
    advertiser: str
    expected_categories: list[str]   # 해당 광고에 적합한 카테고리 (DB 카테고리 기준)
    competitor_brands: list[str]     # 경쟁사 브랜드 목록 (경쟁사 광고 이력 체크용)


TEST_CASES = [
    TestCase(
        id=1,
        name="이니스프리 유기농 스킨케어",
        ad_concept="건강하고 자연스러운 이미지의 뷰티 제품",
        ad_item="유기농 스킨케어 라인",
        advertiser="이니스프리",
        expected_categories=["beauty"],
        competitor_brands=[
            "라네즈", "설화수", "아이오페", "헤라", "VDL", "에뛰드", "미샤",
            "토니모리", "네이처리퍼블릭", "클리오", "롬앤", "아모레퍼시픽",
            "디디에두보",
        ],
    ),
    TestCase(
        id=2,
        name="bhc 뿌링클 야식",
        ad_concept="입맛을 자극하는 야식",
        ad_item="뿌링클",
        advertiser="bhc",
        expected_categories=["food"],
        competitor_brands=[
            "교촌", "BBQ", "굽네치킨", "네네치킨", "호식이두마리치킨",
            "처갓집", "60계치킨", "푸라닭", "노랑통닭",
        ],
    ),
    TestCase(
        id=3,
        name="삼성전자 노트북",
        ad_concept="대학생이나 직장인의 업무 효율을 높여주는 전자기기",
        ad_item="삼성전자 노트북",
        advertiser="삼성전자",
        expected_categories=["tech"],
        competitor_brands=[
            "LG전자", "Apple", "애플", "맥북", "레노버", "ASUS", "에이수스",
            "HP", "델", "MSI", "에이서", "마이크로소프트", "Surface",
        ],
    ),
    TestCase(
        id=4,
        name="나이키 러닝화 신제품",
        ad_concept="달리기를 즐기는 MZ세대를 위한 고성능 러닝화",
        ad_item="나이키 페가수스 41",
        advertiser="나이키",
        expected_categories=["fitness"],
        competitor_brands=[
            "아디다스", "뉴발란스", "아식스", "호카", "살로몬", "Brooks",
            "언더아머", "퓨마", "리복", "미즈노",
        ],
    ),
    TestCase(
        id=5,
        name="에어비앤비 국내 여행",
        ad_concept="감성적인 국내 여행지에서 색다른 숙박 경험",
        ad_item="에어비앤비 국내 숙소",
        advertiser="에어비앤비",
        expected_categories=["travel"],
        competitor_brands=[
            "야놀자", "여기어때", "호텔스닷컴", "부킹닷컴", "익스피디아",
            "트립닷컴", "호텔스컴바인",
        ],
    ),
    TestCase(
        id=6,
        name="무신사 패션 시즌 세일",
        ad_concept="트렌디한 MZ세대를 위한 온라인 패션 플랫폼 할인 행사",
        ad_item="무신사 봄 시즌 오프",
        advertiser="무신사",
        expected_categories=["fashion"],
        competitor_brands=[
            "지그재그", "에이블리", "브랜디", "29CM", "W컨셉",
            "카카오스타일", "SSF샵",
        ],
    ),
    TestCase(
        id=7,
        name="클래스101 온라인 강의",
        ad_concept="직장인과 학생이 집에서 배우는 실용적인 온라인 클래스",
        ad_item="클래스101 프리미엄 구독",
        advertiser="클래스101",
        expected_categories=["education"],
        competitor_brands=[
            "패스트캠퍼스", "인프런", "유데미", "coloso", "탈잉",
            "스킬쉐어", "코세라",
        ],
    ),
    TestCase(
        id=8,
        name="올리브영 건강기능식품",
        ad_concept="바쁜 현대인의 건강 관리를 도와주는 웰니스 제품",
        ad_item="올리브영 비타민·영양제 기획전",
        advertiser="올리브영",
        expected_categories=["lifestyle", "beauty"],
        competitor_brands=[
            "GS25 더팝", "랄라블라", "롭스", "iHerb", "아이허브",
            "정관장", "종근당건강",
        ],
    ),
    TestCase(
        id=9,
        name="배달의민족 배민1",
        ad_concept="빠르고 편리한 음식 배달 서비스로 집에서 즐기는 맛집",
        ad_item="배민1 단건 배달",
        advertiser="우아한형제들",
        expected_categories=["food"],
        competitor_brands=[
            "요기요", "쿠팡이츠", "땡겨요", "위메프오",
        ],
    ),
    TestCase(
        id=10,
        name="LG 스타일러 의류관리기",
        ad_concept="바쁜 직장인의 옷 관리를 도와주는 가전제품",
        ad_item="LG 스타일러 신제품",
        advertiser="LG전자",
        expected_categories=["lifestyle", "tech"],
        competitor_brands=[
            "삼성전자", "밀레", "Haier", "파나소닉",
        ],
    ),
]


# ── 테스트셋 ─────────────────────────────────────────────────────────────────
# TEST_CASES(10개)로 MIPROv2 최적화를 수행한 뒤,
# 최적화에 전혀 사용되지 않은 아래 케이스들로 최종 성능을 검증합니다.

TEST_SET = [
    TestCase(
        id=11,
        name="다이슨 헤어 드라이어",
        ad_concept="프리미엄 헤어케어로 살롱 수준의 홈케어 경험",
        ad_item="다이슨 에어랩 멀티스타일러",
        advertiser="다이슨",
        expected_categories=["beauty", "lifestyle"],
        competitor_brands=[
            "필립스", "파나소닉", "샤오미", "레보", "ghd",
        ],
    ),
    TestCase(
        id=12,
        name="제주항공 국내선 특가",
        ad_concept="가성비 있는 항공권으로 가볍게 떠나는 주말 국내 여행",
        ad_item="제주항공 국내선 특가 항공권",
        advertiser="제주항공",
        expected_categories=["travel"],
        competitor_brands=[
            "진에어", "티웨이항공", "에어부산", "이스타항공", "에어서울",
            "대한항공", "아시아나항공",
        ],
    ),
    TestCase(
        id=13,
        name="GS25 편의점 도시락",
        ad_concept="혼밥족과 직장인을 위한 간편하고 맛있는 편의점 한 끼",
        ad_item="GS25 혜자도시락 신제품",
        advertiser="GS25",
        expected_categories=["food"],
        competitor_brands=[
            "CU", "세븐일레븐", "이마트24", "미니스톱",
        ],
    ),
]

"""50명의 인플루언서 벌크 데이터 시딩 스크립트"""
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from domain.entities.influencer import Influencer
from infrastructure.container import Container


INFLUENCER_DATA = [
    # ===== 뷰티 (7명) =====
    {
        "name": "김소영",
        "email": "soyoung.kim@email.com",
        "categories": ["뷰티"],
        "platforms": {"instagram": 250000, "youtube": 180000},
        "base_price": 800000,
        "engagement_rate": 0.045,
        "description": "데일리 메이크업과 스킨케어 루틴 전문. 자연스러운 메이크업 튜토리얼로 인기.",
    },
    {
        "name": "박지민",
        "email": "jimin.park@email.com",
        "categories": ["뷰티", "라이프스타일"],
        "platforms": {"instagram": 85000, "tiktok": 120000},
        "base_price": 500000,
        "engagement_rate": 0.062,
        "description": "트렌디한 K-뷰티 리뷰어. 신제품 리뷰와 비교 영상이 인기.",
    },
    {
        "name": "이하은",
        "email": "haeun.lee@email.com",
        "categories": ["뷰티"],
        "platforms": {"youtube": 450000, "instagram": 200000},
        "base_price": 1200000,
        "engagement_rate": 0.038,
        "description": "전문 메이크업 아티스트 출신. 고급 메이크업 테크닉과 제품 추천.",
    },
    {
        "name": "최유진",
        "email": "yujin.choi@email.com",
        "categories": ["뷰티", "패션"],
        "platforms": {"instagram": 15000, "tiktok": 8000},
        "base_price": 150000,
        "engagement_rate": 0.075,
        "description": "대학생 뷰티 크리에이터. 가성비 화장품 추천과 학생 메이크업.",
    },
    {
        "name": "정다은",
        "email": "daeun.jung@email.com",
        "categories": ["뷰티"],
        "platforms": {"instagram": 45000, "blog": 20000},
        "base_price": 300000,
        "engagement_rate": 0.055,
        "description": "민감성 피부 전문 뷰티 블로거. 성분 분석과 저자극 제품 리뷰.",
    },
    {
        "name": "한서윤",
        "email": "seoyun.han@email.com",
        "categories": ["뷰티"],
        "platforms": {"youtube": 95000, "instagram": 60000},
        "base_price": 450000,
        "engagement_rate": 0.048,
        "description": "색조 메이크업 전문. 다양한 컬러 메이크업과 시즌별 트렌드 분석.",
    },
    {
        "name": "윤채린",
        "email": "chaerin.yoon@email.com",
        "categories": ["뷰티"],
        "platforms": {"tiktok": 800000, "instagram": 350000},
        "base_price": 1500000,
        "engagement_rate": 0.052,
        "description": "숏폼 뷰티 콘텐츠 전문. 15초 변신 메이크업으로 MZ세대 팬층 보유.",
    },
    # ===== 패션 (6명) =====
    {
        "name": "이서준",
        "email": "seojun.lee@email.com",
        "categories": ["패션"],
        "platforms": {"instagram": 320000, "youtube": 150000},
        "base_price": 900000,
        "engagement_rate": 0.042,
        "description": "남성 패션 인플루언서. 데일리룩과 브랜드 스타일링 추천.",
    },
    {
        "name": "김나연",
        "email": "nayeon.kim@email.com",
        "categories": ["패션", "라이프스타일"],
        "platforms": {"instagram": 180000, "tiktok": 90000},
        "base_price": 700000,
        "engagement_rate": 0.051,
        "description": "여성 데일리 패션. 출근룩, 데이트룩 등 상황별 코디 추천.",
    },
    {
        "name": "박현우",
        "email": "hyunwoo.park@email.com",
        "categories": ["패션"],
        "platforms": {"youtube": 75000, "instagram": 50000},
        "base_price": 400000,
        "engagement_rate": 0.058,
        "description": "스트릿 패션 전문. 언더그라운드 브랜드와 빈티지 스타일링.",
    },
    {
        "name": "오수빈",
        "email": "subin.oh@email.com",
        "categories": ["패션", "뷰티"],
        "platforms": {"instagram": 550000, "youtube": 280000},
        "base_price": 1300000,
        "engagement_rate": 0.039,
        "description": "럭셔리 패션 인플루언서. 하이엔드 브랜드 리뷰와 패션위크 커버리지.",
    },
    {
        "name": "장민서",
        "email": "minseo.jang@email.com",
        "categories": ["패션"],
        "platforms": {"instagram": 25000, "tiktok": 15000},
        "base_price": 200000,
        "engagement_rate": 0.068,
        "description": "지속가능한 패션 추구. 에코패션과 빈티지 리폼 콘텐츠.",
    },
    {
        "name": "신예은",
        "email": "yeeun.shin@email.com",
        "categories": ["패션"],
        "platforms": {"instagram": 95000, "blog": 35000},
        "base_price": 500000,
        "engagement_rate": 0.047,
        "description": "직장인 오피스룩 전문. 합리적 가격대의 세련된 스타일링.",
    },
    # ===== 테크 (5명) =====
    {
        "name": "김태현",
        "email": "taehyun.kim@email.com",
        "categories": ["테크"],
        "platforms": {"youtube": 680000, "blog": 120000},
        "base_price": 1500000,
        "engagement_rate": 0.035,
        "description": "IT 전문 리뷰어. 최신 스마트폰, 노트북, 가젯 심층 리뷰.",
    },
    {
        "name": "이준혁",
        "email": "junhyuk.lee@email.com",
        "categories": ["테크", "게임"],
        "platforms": {"youtube": 250000, "tiktok": 80000},
        "base_price": 800000,
        "engagement_rate": 0.041,
        "description": "게이밍 장비와 PC 하드웨어 전문. 성능 벤치마크와 조립 가이드.",
    },
    {
        "name": "박소현",
        "email": "sohyun.park@email.com",
        "categories": ["테크"],
        "platforms": {"youtube": 55000, "instagram": 30000},
        "base_price": 350000,
        "engagement_rate": 0.053,
        "description": "IT 초보자를 위한 쉬운 테크 리뷰. 가성비 전자제품 추천.",
    },
    {
        "name": "정우진",
        "email": "woojin.jung@email.com",
        "categories": ["테크"],
        "platforms": {"youtube": 180000, "blog": 60000},
        "base_price": 650000,
        "engagement_rate": 0.044,
        "description": "앱/소프트웨어 리뷰 전문. 생산성 도구와 AI 서비스 분석.",
    },
    {
        "name": "한동민",
        "email": "dongmin.han@email.com",
        "categories": ["테크"],
        "platforms": {"youtube": 42000, "blog": 25000},
        "base_price": 280000,
        "engagement_rate": 0.056,
        "description": "스마트홈과 IoT 기기 전문. 가정용 테크 제품 설치 가이드.",
    },
    # ===== 푸드 (6명) =====
    {
        "name": "김민지",
        "email": "minji.kim@email.com",
        "categories": ["푸드"],
        "platforms": {"youtube": 520000, "instagram": 280000},
        "base_price": 1100000,
        "engagement_rate": 0.043,
        "description": "한식 요리 전문 유튜버. 집밥 레시피와 요리 팁 공유.",
    },
    {
        "name": "이영호",
        "email": "youngho.lee@email.com",
        "categories": ["푸드", "여행"],
        "platforms": {"youtube": 180000, "instagram": 100000},
        "base_price": 600000,
        "engagement_rate": 0.049,
        "description": "먹방과 맛집 탐방 전문. 전국 숨은 맛집 발굴.",
    },
    {
        "name": "박수진",
        "email": "sujin.park@email.com",
        "categories": ["푸드"],
        "platforms": {"instagram": 75000, "tiktok": 45000},
        "base_price": 350000,
        "engagement_rate": 0.061,
        "description": "간편 요리와 자취생 레시피 전문. 5분 요리 시리즈 인기.",
    },
    {
        "name": "조현아",
        "email": "hyuna.jo@email.com",
        "categories": ["푸드", "라이프스타일"],
        "platforms": {"instagram": 20000, "blog": 15000},
        "base_price": 180000,
        "engagement_rate": 0.072,
        "description": "비건 요리와 건강식 전문. 식물성 식단과 클린 이팅.",
    },
    {
        "name": "강준서",
        "email": "junseo.kang@email.com",
        "categories": ["푸드"],
        "platforms": {"youtube": 95000, "tiktok": 60000},
        "base_price": 420000,
        "engagement_rate": 0.054,
        "description": "베이킹과 디저트 전문. 홈베이킹 레시피와 카페 디저트 리뷰.",
    },
    {
        "name": "이지은",
        "email": "jieun.lee@email.com",
        "categories": ["푸드"],
        "platforms": {"instagram": 12000, "tiktok": 8000},
        "base_price": 120000,
        "engagement_rate": 0.078,
        "description": "대학생 혼밥 크리에이터. 편의점 요리와 초간단 레시피.",
    },
    # ===== 여행 (5명) =====
    {
        "name": "정하늘",
        "email": "haneul.jung@email.com",
        "categories": ["여행"],
        "platforms": {"youtube": 380000, "instagram": 250000},
        "base_price": 1000000,
        "engagement_rate": 0.040,
        "description": "해외여행 전문 브이로거. 유럽, 동남아 여행 가이드와 경비 정보.",
    },
    {
        "name": "김도윤",
        "email": "doyun.kim@email.com",
        "categories": ["여행", "라이프스타일"],
        "platforms": {"instagram": 150000, "youtube": 80000},
        "base_price": 600000,
        "engagement_rate": 0.047,
        "description": "국내 여행과 호캉스 전문. 숨겨진 국내 명소와 호텔 리뷰.",
    },
    {
        "name": "오지훈",
        "email": "jihoon.oh@email.com",
        "categories": ["여행"],
        "platforms": {"youtube": 65000, "instagram": 40000},
        "base_price": 380000,
        "engagement_rate": 0.052,
        "description": "배낭여행과 저예산 여행 전문. 항공권 꿀팁과 게스트하우스 리뷰.",
    },
    {
        "name": "윤서연",
        "email": "seoyeon.yoon@email.com",
        "categories": ["여행", "푸드"],
        "platforms": {"instagram": 90000, "tiktok": 55000},
        "base_price": 450000,
        "engagement_rate": 0.057,
        "description": "여행지 맛집과 카페 탐방 전문. 감성 여행 브이로그.",
    },
    {
        "name": "임재현",
        "email": "jaehyun.lim@email.com",
        "categories": ["여행"],
        "platforms": {"youtube": 750000, "instagram": 300000},
        "base_price": 1400000,
        "engagement_rate": 0.036,
        "description": "모험 여행과 액티비티 전문. 스카이다이빙, 다이빙 등 익스트림 콘텐츠.",
    },
    # ===== 피트니스 (4명) =====
    {
        "name": "강민호",
        "email": "minho.kang@email.com",
        "categories": ["피트니스"],
        "platforms": {"youtube": 220000, "instagram": 180000},
        "base_price": 750000,
        "engagement_rate": 0.046,
        "description": "헬스 트레이너 출신. 근력 운동 루틴과 식단 관리 전문.",
    },
    {
        "name": "이수아",
        "email": "sua.lee@email.com",
        "categories": ["피트니스", "라이프스타일"],
        "platforms": {"instagram": 130000, "youtube": 70000},
        "base_price": 550000,
        "engagement_rate": 0.053,
        "description": "여성 홈트레이닝 전문. 필라테스, 요가, 홈워크아웃 루틴.",
    },
    {
        "name": "박건우",
        "email": "gunwoo.park@email.com",
        "categories": ["피트니스"],
        "platforms": {"youtube": 45000, "tiktok": 30000},
        "base_price": 280000,
        "engagement_rate": 0.063,
        "description": "크로스핏과 기능성 트레이닝 전문. 운동 초보 가이드.",
    },
    {
        "name": "정예진",
        "email": "yejin.jung@email.com",
        "categories": ["피트니스"],
        "platforms": {"instagram": 18000, "tiktok": 12000},
        "base_price": 160000,
        "engagement_rate": 0.071,
        "description": "다이어트와 바디프로필 전문. 식단 일기와 운동 브이로그.",
    },
    # ===== 게임 (4명) =====
    {
        "name": "김현수",
        "email": "hyunsu.kim@email.com",
        "categories": ["게임"],
        "platforms": {"youtube": 580000, "tiktok": 200000},
        "base_price": 1200000,
        "engagement_rate": 0.037,
        "description": "FPS/배틀로얄 게임 전문 스트리머. 공략과 하이라이트 영상.",
    },
    {
        "name": "이다빈",
        "email": "dabin.lee@email.com",
        "categories": ["게임", "테크"],
        "platforms": {"youtube": 150000, "tiktok": 100000},
        "base_price": 600000,
        "engagement_rate": 0.048,
        "description": "모바일 게임 리뷰 전문. 신작 게임 리뷰와 공략 가이드.",
    },
    {
        "name": "송지호",
        "email": "jiho.song@email.com",
        "categories": ["게임"],
        "platforms": {"youtube": 320000, "instagram": 80000},
        "base_price": 850000,
        "engagement_rate": 0.042,
        "description": "RPG/MMORPG 전문. 게임 스토리 분석과 캐릭터 빌드 가이드.",
    },
    {
        "name": "최우성",
        "email": "woosung.choi@email.com",
        "categories": ["게임"],
        "platforms": {"youtube": 85000, "tiktok": 50000},
        "base_price": 400000,
        "engagement_rate": 0.055,
        "description": "인디 게임과 레트로 게임 전문. 숨겨진 명작 발굴 시리즈.",
    },
    # ===== 음악 (4명) =====
    {
        "name": "박서영",
        "email": "seoyoung.park@email.com",
        "categories": ["음악"],
        "platforms": {"youtube": 420000, "instagram": 180000},
        "base_price": 950000,
        "engagement_rate": 0.041,
        "description": "커버 아티스트. K-POP과 팝 커버 영상으로 인기. 보컬 레슨 콘텐츠.",
    },
    {
        "name": "김재원",
        "email": "jaewon.kim@email.com",
        "categories": ["음악", "라이프스타일"],
        "platforms": {"youtube": 95000, "instagram": 55000},
        "base_price": 420000,
        "engagement_rate": 0.051,
        "description": "기타리스트. 어쿠스틱 커버와 작곡 비하인드 콘텐츠.",
    },
    {
        "name": "이하영",
        "email": "hayoung.lee@email.com",
        "categories": ["음악"],
        "platforms": {"tiktok": 250000, "instagram": 80000},
        "base_price": 550000,
        "engagement_rate": 0.059,
        "description": "틱톡 음악 크리에이터. 15초 커버와 음악 챌린지 기획.",
    },
    {
        "name": "홍승현",
        "email": "seunghyun.hong@email.com",
        "categories": ["음악"],
        "platforms": {"youtube": 25000, "instagram": 15000},
        "base_price": 200000,
        "engagement_rate": 0.065,
        "description": "힙합/R&B 전문 리뷰어. 앨범 리뷰와 아티스트 인터뷰.",
    },
    # ===== 교육 (4명) =====
    {
        "name": "조민석",
        "email": "minseok.jo@email.com",
        "categories": ["교육"],
        "platforms": {"youtube": 280000, "blog": 90000},
        "base_price": 700000,
        "engagement_rate": 0.038,
        "description": "영어 교육 전문. 생활영어, 비즈니스영어, 영어시험 대비 콘텐츠.",
    },
    {
        "name": "김하율",
        "email": "hayul.kim@email.com",
        "categories": ["교육", "테크"],
        "platforms": {"youtube": 65000, "blog": 40000},
        "base_price": 350000,
        "engagement_rate": 0.049,
        "description": "코딩/프로그래밍 교육. 입문자를 위한 개발 강좌와 커리어 조언.",
    },
    {
        "name": "이정민",
        "email": "jungmin.lee@email.com",
        "categories": ["교육"],
        "platforms": {"youtube": 45000, "instagram": 20000},
        "base_price": 250000,
        "engagement_rate": 0.054,
        "description": "자기계발과 공부법 전문. 시간관리, 습관 형성, 독서법 콘텐츠.",
    },
    {
        "name": "박지윤",
        "email": "jiyun.park@email.com",
        "categories": ["교육"],
        "platforms": {"instagram": 12000, "blog": 8000},
        "base_price": 130000,
        "engagement_rate": 0.073,
        "description": "초등학생 학습 전문. 홈스쿨링 팁과 교육용 콘텐츠 추천.",
    },
    # ===== 라이프스타일 (5명) =====
    {
        "name": "송유나",
        "email": "yuna.song@email.com",
        "categories": ["라이프스타일"],
        "platforms": {"youtube": 350000, "instagram": 220000},
        "base_price": 900000,
        "engagement_rate": 0.044,
        "description": "미니멀 라이프와 인테리어 전문. 정리정돈과 공간 활용 팁.",
    },
    {
        "name": "김동현",
        "email": "donghyun.kim@email.com",
        "categories": ["라이프스타일"],
        "platforms": {"youtube": 120000, "instagram": 80000},
        "base_price": 500000,
        "engagement_rate": 0.050,
        "description": "직장인 브이로그와 생산성 콘텐츠. 워라밸과 취미 생활.",
    },
    {
        "name": "이채원",
        "email": "chaewon.lee@email.com",
        "categories": ["라이프스타일", "푸드"],
        "platforms": {"instagram": 65000, "tiktok": 40000},
        "base_price": 320000,
        "engagement_rate": 0.058,
        "description": "신혼 라이프와 살림 전문. 생활 꿀팁과 추천템 리뷰.",
    },
    {
        "name": "정시우",
        "email": "siwoo.jung@email.com",
        "categories": ["라이프스타일"],
        "platforms": {"instagram": 18000, "blog": 10000},
        "base_price": 150000,
        "engagement_rate": 0.069,
        "description": "육아 전문 크리에이터. 육아 팁, 유아용품 리뷰, 아이와 놀이.",
    },
    {
        "name": "황수현",
        "email": "soohyun.hwang@email.com",
        "categories": ["라이프스타일"],
        "platforms": {"youtube": 900000, "instagram": 450000},
        "base_price": 1800000,
        "engagement_rate": 0.033,
        "description": "라이프스타일 메가 인플루언서. 일상 브이로그, 쇼핑, 여행, 맛집 종합 콘텐츠.",
    },
]


def seed_data():
    """벌크 데이터 시딩"""
    container = Container.get_instance()
    repo = container.influencer_repository()
    neo4j_db = container.neo4j_database

    # 기존 데이터 확인
    existing_count = repo.count()
    if existing_count > 0:
        print(f"이미 {existing_count}명의 인플루언서가 등록되어 있습니다.")
        response = input("기존 데이터를 유지하고 추가할까요? (y/n): ").strip().lower()
        if response != "y":
            print("시딩을 취소합니다.")
            return

    print(f"\n{len(INFLUENCER_DATA)}명의 인플루언서 데이터를 추가합니다...\n")

    success_count = 0
    for data in INFLUENCER_DATA:
        try:
            influencer = Influencer.create(
                name=data["name"],
                email=data["email"],
                categories=data["categories"],
                platforms=data["platforms"],
                base_price=data["base_price"],
                description=data["description"],
                engagement_rate=data["engagement_rate"],
            )
            repo.save(influencer)
            neo4j_db.execute_write(
                "MATCH (i:Influencer {id: $id}) SET i:Seed, i.data_source = 'seed'",
                {"id": str(influencer.id)},
            )
            success_count += 1
            print(f"  ✓ {data['name']} ({', '.join(data['categories'])})")
        except Exception as e:
            print(f"  ✗ {data['name']} 저장 실패: {e}")

    print(f"\n완료: {success_count}/{len(INFLUENCER_DATA)}명 저장됨")
    print(f"현재 총 인플루언서 수: {repo.count()}명")


if __name__ == "__main__":
    seed_data()

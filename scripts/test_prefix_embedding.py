"""접두어가 벡터 방향에 미치는 영향 실험

여러 쿼리 × 여러 카테고리 인플루언서로 접두어 효과를 통계적으로 검증
"""

import numpy as np
from llama_index.embeddings.ollama import OllamaEmbedding

OLLAMA_BASE_URL = "http://localhost:11434"
EMBED_MODEL = "bge-m3"

embed_model = OllamaEmbedding(model_name=EMBED_MODEL, base_url=OLLAMA_BASE_URL)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    a, b = np.array(a), np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


# ── 쿼리 (다양한 광고 캠페인) ────────────────────────────────────────────────

QUERIES = {
    "뷰티": "20대 여성 대상 스킨케어 제품 광고",
    "테크": "신형 스마트폰 리뷰 및 언박싱 콘텐츠",
    "피트니스": "헬스보충제 홍보 및 운동 루틴 캠페인",
    "음식": "신메뉴 출시 맛집 인플루언서 협업",
    "여행": "항공사 여행 패키지 프로모션",
}

# ── 인플루언서 (카테고리별, 접두어 유무 쌍) ──────────────────────────────────

INFLUENCERS = [
    {
        "category": "뷰티",
        "without": "김지연: 뷰티 크리에이터로 피부관리와 메이크업 튜토리얼을 전문으로 합니다. 카테고리: 뷰티. 플랫폼: Instagram. 팔로워: 150000명. 참여율: 4.2%",
        "with":    "[전문분야: 뷰티] 김지연: 뷰티 크리에이터로 피부관리와 메이크업 튜토리얼을 전문으로 합니다. 카테고리: 뷰티. 플랫폼: Instagram. 팔로워: 150000명. 참여율: 4.2%",
    },
    {
        "category": "테크",
        "without": "박민수: IT 테크 리뷰어로 최신 가젯과 소프트웨어를 다룹니다. 카테고리: 테크. 플랫폼: YouTube. 팔로워: 200000명. 참여율: 3.8%",
        "with":    "[전문분야: 테크] 박민수: IT 테크 리뷰어로 최신 가젯과 소프트웨어를 다룹니다. 카테고리: 테크. 플랫폼: YouTube. 팔로워: 200000명. 참여율: 3.8%",
    },
    {
        "category": "피트니스",
        "without": "이강훈: 헬스 트레이너 출신 피트니스 유튜버로 운동 루틴과 식단을 공유합니다. 카테고리: 피트니스. 플랫폼: YouTube. 팔로워: 320000명. 참여율: 5.1%",
        "with":    "[전문분야: 피트니스] 이강훈: 헬스 트레이너 출신 피트니스 유튜버로 운동 루틴과 식단을 공유합니다. 카테고리: 피트니스. 플랫폼: YouTube. 팔로워: 320000명. 참여율: 5.1%",
    },
    {
        "category": "음식",
        "without": "최수아: 전국 맛집 탐방과 레시피 콘텐츠를 만드는 푸드 크리에이터입니다. 카테고리: 음식. 플랫폼: Instagram, TikTok. 팔로워: 95000명. 참여율: 6.3%",
        "with":    "[전문분야: 음식] 최수아: 전국 맛집 탐방과 레시피 콘텐츠를 만드는 푸드 크리에이터입니다. 카테고리: 음식. 플랫폼: Instagram, TikTok. 팔로워: 95000명. 참여율: 6.3%",
    },
    {
        "category": "여행",
        "without": "정하늘: 세계 각지를 여행하며 브이로그와 여행 팁을 공유하는 트래블 크리에이터입니다. 카테고리: 여행. 플랫폼: YouTube, Instagram. 팔로워: 410000명. 참여율: 3.5%",
        "with":    "[전문분야: 여행] 정하늘: 세계 각지를 여행하며 브이로그와 여행 팁을 공유하는 트래블 크리에이터입니다. 카테고리: 여행. 플랫폼: YouTube, Instagram. 팔로워: 410000명. 참여율: 3.5%",
    },
]

# ── 임베딩 미리 계산 ──────────────────────────────────────────────────────────

print("임베딩 계산 중...\n")
query_vecs = {cat: embed_model.get_query_embedding(q) for cat, q in QUERIES.items()}

for inf in INFLUENCERS:
    inf["vec_without"] = embed_model.get_text_embedding(inf["without"])
    inf["vec_with"]    = embed_model.get_text_embedding(inf["with"])

# ── 결과 출력 ─────────────────────────────────────────────────────────────────

COL = 10  # 숫자 열 너비

header = f"{'쿼리 카테고리':<10}" + "".join(f"{'[' + i['category'] + ']':>{COL}}" for i in INFLUENCERS)
print(header)
print("-" * len(header))

# 접두어 없음 vs 있음 각각 행 출력, 그 다음 효과(차이) 행
for q_cat, q_vec in query_vecs.items():
    row_wo  = f"{'[' + q_cat + '] 없음':<10}"
    row_wi  = f"{'[' + q_cat + '] 있음':<10}"
    row_eff = f"{'  효과':<10}"
    gains = []
    for inf in INFLUENCERS:
        s_wo = cosine_similarity(q_vec, inf["vec_without"])
        s_wi = cosine_similarity(q_vec, inf["vec_with"])
        gain = s_wi - s_wo
        gains.append(gain)
        row_wo  += f"{s_wo:>{COL}.4f}"
        row_wi  += f"{s_wi:>{COL}.4f}"
        sign = "^" if gain > 0 else "v"
        row_eff += f"{gain:>+{COL-1}.4f}{sign}"
    print(row_wo)
    print(row_wi)
    print(row_eff)
    print()

# ── 요약 통계 ─────────────────────────────────────────────────────────────────

print("=" * len(header))
print("\n[요약] 접두어 효과 (유사 카테고리 쿼리 vs 비유사 카테고리 쿼리)")
print()

for inf in INFLUENCERS:
    same_gains, diff_gains = [], []
    for q_cat, q_vec in query_vecs.items():
        s_wo = cosine_similarity(q_vec, inf["vec_without"])
        s_wi = cosine_similarity(q_vec, inf["vec_with"])
        gain = s_wi - s_wo
        if q_cat == inf["category"]:
            same_gains.append(gain)
        else:
            diff_gains.append(gain)
    print(f"  {inf['category']} 인플루언서:")
    print(f"    일치 쿼리 효과: {same_gains[0]:+.4f}")
    print(f"    비일치 평균:    {np.mean(diff_gains):+.4f}")
    verdict = "도메인 방향 강화 OK" if same_gains[0] > np.mean(diff_gains) else "효과 없음 / 역효과"
    print(f"    -> 접두어가 {verdict}")
    print()

import datetime
import math
import os
import urllib.parse
import folium
import pandas as pd
import requests
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(page_title="AI 여행 동선 & 예산 플래너", page_icon="✈️", layout="centered")

# ==========================================
# 0. 레퍼런스 스타일 커스텀 CSS
# ==========================================
st.markdown(
    """
    <style>
    .place-card {
        border: 1px solid #e6e8ec;
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 10px;
        background-color: #ffffff;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .place-desc {
        color: #374151;
        font-size: 13.5px;
        line-height: 1.6;
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px dashed #e5e7eb;
    }
    .badge {
        display: inline-block;
        padding: 2px 9px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        margin-right: 6px;
        margin-bottom: 4px;
    }
    .badge-num { background: #6b4ce6; color: #fff; border-radius: 6px; padding: 2px 7px; font-weight: 700; margin-right: 6px; }
    .badge-cat-tour { background: #e8f5e9; color: #2e7d32; }
    .badge-cat-food { background: #ffebee; color: #c62828; }
    .badge-cat-cafe { background: #fff8e1; color: #f57f17; }
    .badge-cat-custom { background: #fce4ec; color: #c2185b; }
    .badge-slot { background: #ede7f6; color: #5e35b1; }
    .badge-move { background: #e3f2fd; color: #1565c0; }
    .badge-cost { background: #fff3e0; color: #e65100; }
    .route-row {
        display: flex;
        align-items: center;
        padding: 8px 4px;
        border-bottom: 1px dashed #e5e7eb;
    }
    .route-dot {
        width: 26px;
        height: 26px;
        border-radius: 50%;
        color: #fff;
        font-weight: 700;
        font-size: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
        margin-right: 10px;
        flex-shrink: 0;
    }
    .legend-box {
        display: flex;
        gap: 14px;
        flex-wrap: wrap;
        font-size: 12.5px;
        color: #374151;
        background: #f9fafb;
        border: 1px solid #e5e7eb;
        border-radius: 10px;
        padding: 8px 12px;
        margin-bottom: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==========================================
# 1. 기본 설정 및 파트너스 링크 관리
# ==========================================
DATA_FILE = "places.csv"

PARTNER_IDS = {
    "agoda_cid": "YOUR_PARTNER_ID",
    "trip_alliance": "YOUR_ALLIANCE_ID",
    "trip_sid": "YOUR_SID",
    "mrt_partner": "YOUR_PARTNER_ID",
    "coupang_link": "https://link.coupang.com/a/YOUR_PARTNER_ID",
}

QUERY_TEMPLATES = [
    "{city} 맛집",
    "{city} 식당 추천",
    "{city} 감성 카페",
    "{city} 상점가",
    "{city} 야경 전망대",
    "{city} 관광지",
    "{city} 공원 명소",
    "{city} 이자카야 야시장",
    "{city} 쇼핑몰 백화점",
]

FLIGHT_DEST_KEYWORDS = [
    "오사카", "도쿄", "후쿠오카", "삿포로", "오키나와", "나고야", "교토",
    "타이베이", "타이난", "가오슝", "대만", "홍콩", "마카오",
    "방콕", "치앙마이", "푸켓", "다낭", "나트랑", "하노이", "호치민", "푸꾸옥",
    "싱가포르", "세부", "보라카이", "발리", "괌", "사이판",
    "파리", "런던", "로마", "바르셀로나", "프라하", "뉴욕", "LA", "하와이", "시드니",
    "제주", "제주도",
]

GROUP_OPTIONS = {
    "남자 개인": 1,
    "여자 개인": 1,
    "친구들(남자)": 3,
    "친구들(여자)": 3,
    "커플": 2,
    "어르신 포함 가족": 4,
    "자녀 포함 가족": 4,
    "대가족": 6,
}

INTENSITY_SLOTS = {
    "기본": ["호텔 조식/휴식", "점심", "오후 일정", "저녁", "저녁/심야 일정"],
    "부지런": ["호텔 조식", "오전 일정", "점심", "오후 일정", "저녁", "저녁 일정", "심야 일정"],
    "여유": ["호텔 휴식", "점심", "오후 일정", "저녁", "저녁 간단 일정"],
}

HOTEL_TIERS = {
    "호텔 (30만원 이상)": {"min": 300000, "avg": 380000, "query": "럭셔리 호텔 5성급"},
    "호텔 (30만원 이하)": {"min": 100000, "avg": 180000, "query": "가성비 호텔 3~4성급"},
    "모텔": {"min": 50000, "avg": 85000, "query": "모텔 비즈니스호텔"},
    "게스트하우스": {"min": 25000, "avg": 45000, "query": "게스트하우스 호스텔"},
}

TRANSPORT_OPTIONS = [
    "버스/지하철 (먼 거리는 택시)",
    "자차/렌트",
    "택시 위주 대중교통",
    "도보 위주 (30분 이상)",
]

PLAN_STYLES = {
    "1안 (최단거리 최적화)": {"color": "#6b4ce6", "desc": "이동시간·와리가리를 최소화한 효율 동선"},
    "2안 (인기·평점 TOP)": {"color": "#e53935", "desc": "구글 평점·리뷰 최상위 핵심 명소 위주"},
    "3안 (맛집·밸런스)": {"color": "#0284c7", "desc": "검증된 식당·야경·휴식을 균형 있게 배분"},
}

DAY_COLORS = ["#6b4ce6", "#e53935", "#0284c7", "#16a34a", "#f59e0b", "#ec4899"]

TIME_SLOTS_OPTIONS = ["아침", "오전", "점심", "오후", "저녁", "야간"]

# 동일 메뉴 중복 방지를 위한 대표 음식 카테고리 키워드 매핑
FOOD_SUBCATEGORY_KEYWORDS = {
    "규카츠": ["규카츠", "비프커틀릿", "beef cutlet"],
    "돈카츠": ["돈카츠", "돈가스", "카츠", "tonkatsu"],
    "라멘": ["라멘", "라면", "츠케멘", "ramen"],
    "스시/초밥": ["스시", "초밥", "오마카세", "sushi"],
    "오니기리": ["오니기리", "주먹밥", "onigiri"],
    "야키니쿠": ["야키니쿠", "와규", "고기구이", "불고기", "yakiniku"],
    "오코노미야키": ["오코노미야키", "몬자야키", "okonomiyaki"],
    "타코야키": ["타코야키", "takoyaki"],
    "우동/소바": ["우동", "소바", "udon", "soba"],
    "텐동/덮밥": ["텐동", "규동", "카츠동", "카이센동", "덮밥", "donburi"],
    "장어덮밥": ["장어", "우나기", "히츠마부시", "unagi"],
    "이자카야": ["이자카야", "야키토리", "꼬치", "izakaya"],
    "카레": ["카레", "커리", "curry"],
    "쿠시카츠": ["쿠시카츠", "튀김꼬치"],
    "함바그/스테이크": ["함바그", "스테이크", "hamburger"],
    "파스타/피자": ["파스타", "피자", "이탈리안", "pasta", "pizza"],
}

SIGNATURE_MENU_HINTS = {
    "규카츠": "레어 상태로 나오는 소고기 등심 규카츠를 개인 화로에 원하는 굽기로 구워 먹는 것이 대표 메뉴입니다. 와사비·간장·특제 소스 조합과 양배추 샐러드, 미소국 세트 구성이 인기입니다.",
    "돈카츠": "두툼한 등심(로스)·안심(히레) 돈카츠 정식이 주력입니다. 바삭한 튀김옷과 육즙이 특징이며, 밥·장국·양배추와 곁들여 든든한 한 끼로 좋습니다.",
    "라멘": "진한 돈코츠·쇼유·미소 육수 라멘에 차슈·반숙계란(아지타마고) 토핑 조합이 대표적입니다. 면 굵기나 국물 진하기를 취향껏 조절할 수 있어 회전율이 빠른 편입니다.",
    "스시/초밥": "당일 공수한 제철 생선 니기리 초밥과 모둠 사시미가 대표 메뉴입니다. 참치 뱃살(오도로)·연어·성게(우니) 등 단품 추가 주문이 가능해 예산에 맞게 조절할 수 있습니다.",
    "오니기리": "갓 지은 밥에 명란마요·연어·차슈·달걀노른자 등 속재료를 듬뿍 넣은 수제 주먹밥이 주력입니다. 1개 단위로 부담 없이 주문할 수 있어 가성비 아침·점심으로 인기가 많습니다.",
    "야키니쿠": "소고기 우설(규탄)·갈비·안창살 등 부위별 와규 숯불구이가 대표 메뉴입니다. 모둠 세트와 하이볼/생맥주 조합이 인기가 높습니다.",
    "오코노미야키": "철판에 즉석으로 구워주는 돼지고기·오징어 오코노미야키와 야키소바가 대표적입니다. 특제 소스·마요네즈·가쓰오부시를 얹어 먹는 현지 대표 메뉴입니다.",
    "타코야키": "겉은 바삭하고 속은 촉촉한 문어 타코야키(네기·명란·치즈 토핑 등)가 주력입니다. 테이크아웃으로 간편하게 즐기기 좋습니다.",
    "우동/소바": "쫄깃한 면발의 가케·자루·니쿠(고기) 우동 및 메밀 소바가 대표 메뉴입니다. 바삭한 덴푸라(튀김) 토핑을 곁들이는 구성이 인기가 많습니다.",
    "텐동/덮밥": "새우·장어·야채 튀김을 올린 텐동이나 규동·카이센동(해산물 덮밥)이 대표 메뉴입니다. 한 그릇으로 빠르고 든든하게 식사하기 좋습니다.",
    "장어덮밥": "숯불에 구워 달짝지근한 간장 소스를 발라낸 장어덮밥(우나기동·히츠마부시)이 주력입니다. 그대로 먹기·양념 곁들이기·육수 말아 먹기(오차즈케) 순서로 즐깁니다.",
    "이자카야": "야키토리(닭꼬치)·사시미·가라아게 등 안주류와 생맥주·하이볼·사케가 주력입니다. 저녁이나 심야 일정에서 가볍게 한잔하며 하루를 마무리하기 좋습니다.",
    "카레": "진한 일본식 카레라이스·수프카레에 가츠·치즈·소시지 토핑을 얹어 먹는 것이 대표 메뉴입니다.",
    "쿠시카츠": "소고기·새우·연근·치즈 등 다양한 재료를 얇은 튀김옷으로 바삭하게 튀겨낸 꼬치 요리가 대표적입니다.",
    "함바그/스테이크": "육즙 가득한 철판 함바그 스테이크와 데미글라스·오니온 소스 조합이 인기 메뉴입니다.",
}

# ==========================================
# 2. 거리·시간·동선 최적화(TSP) 유틸리티
# ==========================================
def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def optimize_tsp_2opt(df_day):
    n = len(df_day)
    if n <= 2:
        return df_day.reset_index(drop=True)
    pts = df_day.reset_index(drop=True)
    unvisited = list(range(1, n))
    order = [0]
    while unvisited:
        last = order[-1]
        nxt = min(
            unvisited,
            key=lambda j: haversine_km(pts.loc[last, "lat"], pts.loc[last, "lon"], pts.loc[j, "lat"], pts.loc[j, "lon"]),
        )
        order.append(nxt)
        unvisited.remove(nxt)
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                if j - i == 1:
                    continue
                a, b = order[i - 1], order[i]
                c = order[j]
                d = order[j + 1] if j + 1 < n else None
                cur_d = haversine_km(pts.loc[a, "lat"], pts.loc[a, "lon"], pts.loc[b, "lat"], pts.loc[b, "lon"])
                new_d = haversine_km(pts.loc[a, "lat"], pts.loc[a, "lon"], pts.loc[c, "lat"], pts.loc[c, "lon"])
                if d is not None:
                    cur_d += haversine_km(pts.loc[c, "lat"], pts.loc[c, "lon"], pts.loc[d, "lat"], pts.loc[d, "lon"])
                    new_d += haversine_km(pts.loc[b, "lat"], pts.loc[b, "lon"], pts.loc[d, "lat"], pts.loc[d, "lon"])
                if new_d + 1e-6 < cur_d:
                    order[i : j + 1] = reversed(order[i : j + 1])
                    improved = True
    return pts.iloc[order].reset_index(drop=True)

INTERCITY_TRANSIT_GUIDE = {
    ("서울", "인천공항"): [
        "공항철도(AREX 직통): 서울역 → 인천공항 약 43분 (약 11,000원)",
        "공항 리무진버스: 시내 주요 거점 → 인천공항 약 60~80분 (약 17,000원)",
    ],
    ("오사카", "교토"): [
        "고속철도(JR 신쾌속): 오사카역 → 교토역 약 30분 (1인 약 5,500원)",
        "한큐전철(특급): 우메다 → 가와라마치 약 45분 (1인 약 4,000원)",
    ],
    ("교토", "오사카"): [
        "고속철도(JR 신쾌속): 교토역 → 오사카역 약 30분 (1인 약 5,500원)",
        "한큐전철(특급): 가와라마치 → 우메다 약 45분 (1인 약 4,000원)",
    ],
    ("오사카", "고베"): [
        "고속철도(JR 신쾌속): 오사카역 → 산노미야 약 22분 (1인 약 4,000원)",
        "한신/한큐전철: 우메다 → 산노미야 약 30분 (1인 약 3,200원)",
    ],
    ("오사카", "후쿠오카"): [
        "고속철도(산요 신칸센 노조미): 신오사카 → 하카타 약 2시간 45분 (1인 약 145,000원)",
        "국내선 항공: 간사이/이타미 → 후쿠오카 약 1시간 15분 (비행기 이동)",
    ],
    ("교토", "후쿠오카"): [
        "고속철도(신칸센 노조미): 교토 → 하카타 약 2시간 45분 (1인 약 155,000원)",
        "JR+항공: 교토 → 간사이/이타미(약 1시간 20분) → 후쿠오카(약 1시간 15분, 비행기 이동)",
    ],
    ("오사카", "도쿄"): [
        "고속철도(도카이도 신칸센 노조미): 신오사카 → 도쿄 약 2시간 30분 (1인 약 135,000원)",
        "국내선 항공: 간사이/이타미 → 하네다/나리타 약 1시간 15분 (비행기 이동)",
    ],
    ("교토", "도쿄"): [
        "고속철도(도카이도 신칸센 노조미): 교토 → 도쿄 약 2시간 15분 (1인 약 130,000원)",
        "고속버스(야간): 교토 → 신주쿠/도쿄 약 7~8시간 (1인 약 50,000~80,000원)",
    ],
    ("후쿠오카", "유후인"): [
        "고속철도(JR 특급 유후인노모리): 하카타 → 유후인 약 2시간 15분 (1인 약 50,000원)",
        "고속버스: 하카타/텐진 → 유후인 약 2시간 (1인 약 30,000원)",
    ],
    ("후쿠오카", "벳푸"): [
        "고속철도(JR 특급 소닉): 하카타 → 벳푸 약 2시간 (1인 약 52,000원)",
        "고속버스: 하카타/텐진 → 벳푸 약 2시간 30분 (1인 약 32,000원)",
    ],
}

def get_intercity_transit_options(city_from, city_to):
    f, t = str(city_from).strip(), str(city_to).strip()
    if (f, t) in INTERCITY_TRANSIT_GUIDE:
        return INTERCITY_TRANSIT_GUIDE[(f, t)]
    for (k1, k2), opts in INTERCITY_TRANSIT_GUIDE.items():
        if k1 in f and k2 in t:
            return opts
    return [
        f"고속철도(신칸센/KTX 등): {f} → {t} (약 30분~2시간 45분 · 1인 약 15,000~150,000원)",
        f"고속버스/국내선: {f} → {t} (교통 상황에 따라 약 1시간~3시간)",
    ]

def estimate_leg(dist_km, transport_mode):
    walk_min = dist_km / 4.2 * 60.0
    if walk_min <= 30.0:
        return max(3, int(round(walk_min))), "도보", 0
    if transport_mode == "도보 위주 (30분 이상)":
        return max(5, int(round(walk_min))), "도보", 0
    if transport_mode == "자차/렌트":
        return max(5, int(round((dist_km * 1.35) / 28.0 * 60.0))), "자차/렌트", int(round(dist_km * 250))
    if transport_mode == "택시 위주 대중교통":
        return max(5, int(round((dist_km * 1.35) / 26.0 * 60.0))), "택시", int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
    if dist_km > 12.0:
        return max(10, int(round((dist_km * 1.35) / 28.0 * 60.0))), "택시(장거리)", int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
    return max(8, int(round((dist_km * 1.3) / 18.0 * 60.0 + 7))), "버스/지하철", 1500

def needs_flight(origin, destination):
    o, d = origin.strip(), destination.strip()
    if not d or o == d:
        return False
    for kw in FLIGHT_DEST_KEYWORDS:
        if kw in d or kw in o:
            if kw in d and kw in o:
                return False
            return True
    return False

def classify_simple_cat(cat_text, query_tag, name_text=""):
    t = f"{cat_text} {query_tag} {name_text}"
    if any(k in t for k in ["카페", "커피", "베이커리", "디저트", "로스팅", "스타벅스", "빵", "킷사"]):
        return "카페"
    if any(k in t for k in ["맛집", "식당", "음식", "레스토랑", "라멘", "스시", "초밥", "야키니쿠", "이자카야", "우동", "소바", "규카츠", "돈카츠", "오니기리", "오코노미야키", "구이", "요리"]):
        return "맛집"
    return "관광지"

def detect_food_subcategory(name_text, cat_text=""):
    t = f"{name_text} {cat_text}".lower()
    for subcat, kws in FOOD_SUBCATEGORY_KEYWORDS.items():
        if any(k.lower() in t for k in kws):
            return subcat
    return str(cat_text).strip() or "기타 음식"

def make_rich_description(row, city):
    name = str(row["name"])
    cat = str(row["cat"])
    simple = str(row["simple_cat"])
    subcat = str(row.get("food_subcat", ""))
    rating = float(row["rating"])
    reviews = int(row["review_count"])
    summary = str(row.get("summary", "")).strip()
    is_custom = bool(row.get("is_custom", False))

    lines = []
    if is_custom:
        if row.get("custom_kw") == "기념품샵":
            lines.append("🎁 **기념품 쇼핑 필수 방문지**로 선택하신 날짜 동선에 반영되었습니다. 현지 과자·캐릭터 굿즈·화장품·기념품 구매에 추천합니다.")
        else:
            lines.append(f"사용자님이 직접 추가하신 **'{row.get('custom_kw', '필수 테마')}' 필수 방문지**로, 선택하신 날짜·시간대에 배치되었습니다.")

    if summary and summary.lower() != "nan":
        lines.append(summary)

    if any(k in name for k in ["상점가", "시장", "아케이드", "아메무라", "야시장"]):
        lines.append(f"{city}를 대표하는 대형 쇼핑·먹거리 구역으로 의류·기념품·드럭스토어 쇼핑과 식사를 한 번에 해결할 수 있습니다.")
        lines.append("대표 먹거리: 길거리 간식(타코야키·꼬치·크레페·말차 디저트)부터 현지 라멘, 오코노미야키, 덮밥, 이자카야까지 다양한 식당이 밀집해 있습니다.")
        lines.append("방문 팁: 저녁 시간대에는 유동인구가 많고 일부 인기 점포는 웨이팅이 발생하니, 식사는 피크타임 전후로 방문하는 것을 추천합니다.")
    elif simple == "맛집":
        menu_info = SIGNATURE_MENU_HINTS.get(
            subcat,
            f"'{cat}' 전문점으로 현지인·여행객 모두 만족도가 높은 식사 메뉴(대표 단품 및 세트 구성)를 판매합니다.",
        )
        lines.append(menu_info)
        lines.append(f"유형: {subcat} · 구글 평점 ⭐ {rating} (리뷰 {reviews:,}개) 기준으로 검증된 메인 식사 스팟입니다.")
        lines.append("방문 팁: 인기 맛집은 오픈 직후나 오후 2시 전후에 방문하면 대기 시간을 줄일 수 있으며, 현금/카드 결제 가능 여부를 미리 확인하세요.")
    elif simple == "카페":
        lines.append("시그니처 스페셜티 커피·핸드드립·라떼류와 함께 수제 디저트(케이크·구움과자·토스트 등)를 판매하는 인기 카페입니다.")
        lines.append(f"구글 평점 ⭐ {rating} (리뷰 {reviews:,}개)의 감성 공간으로, 오후 일정 사이 휴식이나 사진 촬영 스팟으로 잘 어울립니다.")
        lines.append("방문 팁: 주말 오후에는 좌석이 빨리 차는 편이며, 테이크아웃해 주변 상점가나 거리 산책과 함께 즐기기에도 좋습니다.")
    else:
        lines.append(f"{city} 여행에서 만족도가 높은 '{cat}' 핵심 명소로, 볼거리와 포토스팟·주변 상권이 잘 어우러져 있습니다.")
        lines.append(f"구글 평점 ⭐ {rating} (리뷰 {reviews:,}개)이며, 앞뒤 식사·카페 동선과 가깝게 묶어 이동 피로를 줄였습니다.")
        lines.append("방문 팁: 운영시간이나 휴무일이 요일별로 다를 수 있으니 출발 전 아래 '구글맵에서 보기'로 최신 영업 정보를 확인하세요.")

    return "<br>".join(lines[:4])

def insert_by_time(chunk_df, row_df, time_choices):
    """시간대(아침/오전/점심/오후/저녁/야간, 복수 선택)를 모두 반영해 해당 시간대 슬롯을 대체/배치"""
    if chunk_df.empty:
        return row_df.copy()
    if isinstance(time_choices, str):
        time_list = [time_choices]
    else:
        time_list = list(time_choices) if time_choices else []

    if not time_list:
        merged = pd.concat([chunk_df, row_df], ignore_index=True)
        return optimize_tsp_2opt(merged)

    order_map = {"아침": 0, "오전": 1, "점심": 2, "오후": 3, "저녁": 4, "야간": 5}
    sorted_times = sorted(set(time_list), key=lambda x: order_map.get(x, 3))
    primary = sorted_times[0]

    # 체크된 시간대에 해당하는 기존 슬롯 인덱스 계산 (동일 시간대 중복 방지를 위해 대체)
    n = len(chunk_df)
    slot_to_idx = {
        "아침": 0,
        "오전": min(0, max(0, n - 1)),
        "점심": min(max(0, n // 3), max(0, n - 1)),
        "오후": min(max(0, n // 2), max(0, n - 1)),
        "저녁": min(max(0, (n * 2) // 3), max(0, n - 1)),
        "야간": max(0, n - 1),
    }

    # 복수 시간대 선택 시, 해당 범위의 기존 일반 일정(필수/기념품 제외)을 제거하고 한 번에 배치
    remove_idxs = set()
    if len(sorted_times) >= 2:
        start_idx = slot_to_idx[sorted_times[0]]
        end_idx = slot_to_idx[sorted_times[-1]]
        for i in range(start_idx, end_idx + 1):
            if not bool(chunk_df.iloc[i].get("is_custom", False)):
                remove_idxs.add(i)

    remaining_df = chunk_df.drop(chunk_df.index[list(remove_idxs)]).reset_index(drop=True) if remove_idxs else chunk_df.copy()

    # 남은 일정에서 가장 이른 선택 시간대 위치에 삽입
    m = len(remaining_df)
    if m == 0:
        return row_df.copy()
    if primary == "아침":
        pos = 0
    elif primary == "오전":
        pos = min(1, m) if m >= 2 else 0
    elif primary == "점심":
        pos = max(1, m // 3)
    elif primary == "오후":
        pos = max(1, m // 2)
    elif primary == "저녁":
        pos = max(1, (m * 2) // 3)
    elif primary == "야간":
        pos = m
    else:
        return optimize_tsp_2opt(pd.concat([remaining_df, row_df], ignore_index=True))

    return pd.concat([remaining_df.iloc[:pos], row_df, remaining_df.iloc[pos:]], ignore_index=True)

def build_day_with_strict_slots(pool_df, visit_slots, used_names, used_food_subcats, allow_repeat_keywords, optimize_mode="distance", max_day_budget_pp=None):
    avail = pool_df[~pool_df["name"].isin(used_names)].copy()
    if avail.empty:
        return pd.DataFrame()

    picked_rows = []
    local_used = set()
    local_food_subcats = set()

    def is_food_allowed(subcat_val, name_val):
        for kw in allow_repeat_keywords:
            if kw and (kw.lower() in subcat_val.lower() or kw.lower() in str(name_val).lower()):
                return True
        if subcat_val in ("기타 음식", ""):
            return True
        return (subcat_val not in used_food_subcats) and (subcat_val not in local_food_subcats)

    spent_pp = [0]

    def pick_one(candidates, anchor=None, check_food_dup=False, allow_over_budget=False):
        c = candidates[~candidates["name"].isin(local_used)]
        if check_food_dup and not c.empty:
            filtered = c[c.apply(lambda r: is_food_allowed(str(r.get("food_subcat", "")), r["name"]), axis=1)]
            if not filtered.empty:
                c = filtered
        if max_day_budget_pp is not None and not allow_over_budget and not c.empty:
            remain = max_day_budget_pp - spent_pp[0]
            within = c[c["cost"] <= remain]
            if not within.empty:
                c = within
            else:
                # 예산 초과 시에도 일정이 비지 않도록 가장 저렴한 후보(3점대 포함)로 폴백
                c = c.sort_values(by=["cost", "score"], ascending=[True, False])
        if c.empty:
            return None
        if optimize_mode == "distance" and anchor is not None:
            c = c.assign(_d=c.apply(lambda r: haversine_km(anchor[0], anchor[1], r["lat"], r["lon"]), axis=1)).sort_values(by=["_d", "score"], ascending=[True, False])
        elif optimize_mode == "top":
            c = c.sort_values(by=["score", "rating"], ascending=[False, False])
        else:
            if anchor is not None:
                c = c.assign(_d=c.apply(lambda r: haversine_km(anchor[0], anchor[1], r["lat"], r["lon"]), axis=1))
                c = c.assign(_bal=c["score"] - 0.15 * c["_d"]).sort_values(by="_bal", ascending=False)
            else:
                c = c.sort_values(by="score", ascending=False)
        row = c.iloc[0].copy()
        local_used.add(row["name"])
        spent_pp[0] += int(row["cost"])
        if row["simple_cat"] == "맛집":
            sc = str(row.get("food_subcat", ""))
            if sc and sc != "기타 음식":
                local_food_subcats.add(sc)
        return row

    food_pool = avail[avail["simple_cat"] == "맛집"]
    food_or_market = avail[(avail["simple_cat"] == "맛집") | avail["name"].astype(str).str.contains("상점가|시장|야시장", regex=True)]
    tour_pool = avail[avail["simple_cat"] == "관광지"]
    cafe_pool = avail[avail["simple_cat"] == "카페"]

    anchor = None
    for slot in visit_slots:
        if slot in ["점심", "저녁"]:
            r = pick_one(food_pool, anchor, check_food_dup=True)
            if r is None:
                # 미방문 맛집이 부족해도 관광지/카페로 대체하지 않고, 맛집 풀에서만 다시 선정
                all_food_pool = pool_df[pool_df["simple_cat"] == "맛집"].copy() if "simple_cat" in pool_df.columns else pd.DataFrame()
                if not all_food_pool.empty:
                    r = pick_one(all_food_pool, anchor, check_food_dup=False, allow_over_budget=True)
            if r is None:
                r = pick_one(food_or_market, anchor, check_food_dup=False, allow_over_budget=True)
        elif "오전" in slot or "오후" in slot:
            r = pick_one(tour_pool, anchor)
            if r is None:
                r = pick_one(cafe_pool, anchor)
            if r is None:
                r = pick_one(avail, anchor)
        else:
            r = pick_one(avail[avail["simple_cat"].isin(["관광지", "맛집", "카페"])], anchor, check_food_dup=True)
            if r is None:
                r = pick_one(avail, anchor)
        # 미방문 장소가 소진된 경우(장기 체류 등), 3점대 이하 포함 전체 풀에서 재선정하여 빈 일정 방지
        if r is None and not pool_df.empty:
            fallback_pool = pool_df[~pool_df["name"].isin(local_used)].copy()
            if not fallback_pool.empty:
                if optimize_mode == "distance" and anchor is not None:
                    fallback_pool = fallback_pool.assign(
                        _d=fallback_pool.apply(lambda x: haversine_km(anchor[0], anchor[1], x["lat"], x["lon"]), axis=1)
                    ).sort_values(by=["_d", "score"], ascending=[True, False])
                else:
                    fallback_pool = fallback_pool.sort_values(by=["score", "rating"], ascending=[False, False])
                r = fallback_pool.iloc[0].copy()
                local_used.add(r["name"])
                spent_pp[0] += int(r["cost"])
        if r is not None:
            picked_rows.append(r)
            anchor = (r["lat"], r["lon"])

    if not picked_rows:
        return pd.DataFrame()

    day_df = pd.DataFrame(picked_rows).reset_index(drop=True)
    day_df = optimize_tsp_2opt(day_df)
    day_df["slot_name"] = [visit_slots[i] if i < len(visit_slots) else "자유 일정" for i in range(len(day_df))]
    used_names.update(day_df["name"].tolist())
    used_food_subcats.update(local_food_subcats)
    return day_df

def ensure_lunch_and_dinner(day_df, pool_df, allow_repeat_kws=None):
    """놀이공원 등 오전/점심/오후 내부 식사 해결 예외를 제외하고, 점심·저녁 식사가 반드시 포함되도록 보장"""
    if pool_df is None or pool_df.empty:
        return day_df

    df_out = day_df.copy() if not day_df.empty else pd.DataFrame()
    if df_out.empty:
        return df_out

    # 커스텀 필수 일정이 해당 식사 시간대를 커버하는지 확인 (예: 놀이공원 오전/점심/오후 -> 점심 내부 해결)
    slot_texts = df_out["slot_name"].astype(str).tolist() if "slot_name" in df_out.columns else []
    custom_mask = df_out["is_custom"].fillna(False).astype(bool) if "is_custom" in df_out.columns else pd.Series([False] * len(df_out))
    custom_slots = " ".join(df_out.loc[custom_mask, "slot_name"].astype(str).tolist())

    lunch_covered = (
        ("점심" in custom_slots)
        or ("오전" in custom_slots and "오후" in custom_slots)
        or any("점심" in s for s in slot_texts)
    )
    dinner_covered = (
        ("저녁" in custom_slots)
        or any("저녁" in s for s in slot_texts)
    )

    used_names = set(df_out["name"].astype(str).tolist())
    food_pool = pool_df[pool_df["simple_cat"] == "맛집"].copy() if "simple_cat" in pool_df.columns else pool_df.copy()
    if food_pool.empty:
        food_pool = pool_df.copy()

    def _pick_meal_row(target_slot):
        # 점심/저녁은 반드시 식사류(맛집)에서만 선택
        cand = food_pool[~food_pool["name"].astype(str).isin(used_names)]
        if cand.empty:
            cand = food_pool
        if cand.empty:
            # 혹시 food_pool 자체가 비어있다면 식당 키워드 포함 항목 우선
            _meal_kw = pool_df["name"].astype(str).str.contains("식당|맛집|라멘|스시|초밥|우동|소바|규카츠|돈카츠|야키니쿠|이자카야|덮밥|카레|파스타|피자|스테이크|함바그|버거|시장", regex=True)
            cand = pool_df[_meal_kw] if _meal_kw.any() else pool_df
        row = cand.sort_values(by=["score", "rating"], ascending=[False, False]).iloc[0].copy()
        row["slot_name"] = target_slot
        row["is_custom"] = False
        row["custom_kw"] = ""
        used_names.add(str(row["name"]))
        return pd.DataFrame([row])

    if not lunch_covered:
        lunch_row = _pick_meal_row("점심")
        df_out = insert_by_time(df_out, lunch_row, ["점심"])

    if not dinner_covered:
        dinner_row = _pick_meal_row("저녁")
        df_out = insert_by_time(df_out, dinner_row, ["저녁"])

    return df_out.reset_index(drop=True)

def build_plan_trip(city_df, days, visit_slots, mode_key, allow_repeat_keywords, max_day_budget_pp=None):
    used = set()
    used_food_subcats = set()
    buckets = []
    # 커스텀(필수 키워드/기념품샵)은 기본 생성 단계에서 빼고,
    # 사용자가 지정한 날짜/시간대에만 정확히 삽입하여 중복(예: 라멘 3일 뜨는 버그)을 원천 차단
    base_df = city_df[~city_df.get("is_custom", False)].copy() if "is_custom" in city_df.columns else city_df.copy()

    if mode_key == "1안 (최단거리 최적화)":
        opt_mode = "distance"
        base_df = base_df.sort_values(by=["score"], ascending=False)
    elif mode_key == "2안 (인기·평점 TOP)":
        opt_mode = "top"
        base_df = base_df.sort_values(by=["score", "review_count"], ascending=[False, False])
    else:
        opt_mode = "balance"
        base_df = base_df.sort_values(by=["pref", "score"], ascending=[True, False])

    for d in range(days):
        if mode_key == "2안 (인기·평점 TOP)" and d == 0 and len(base_df) > 4:
            sub = pd.concat([base_df.iloc[1:], base_df.iloc[:1]], ignore_index=True)
        else:
            sub = base_df
        day_df = build_day_with_strict_slots(sub, visit_slots, used, used_food_subcats, allow_repeat_keywords, optimize_mode=opt_mode, max_day_budget_pp=max_day_budget_pp)
        buckets.append(day_df)
    return buckets

def _fmt_hhmm(total_min):
    total_min = int(total_min) % (24 * 60)
    return f"{total_min // 60:02d}:{total_min % 60:02d}"

def _est_flight_duration_min(dest):
    d = str(dest)
    if "제주" in d:
        return 70
    if any(k in d for k in ["오사카", "후쿠오카", "나고야", "교토"]):
        return 110
    if any(k in d for k in ["도쿄", "삿포로", "오키나와", "타이베이", "타이난", "가오슝", "대만"]):
        return 150
    if any(k in d for k in ["홍콩", "마카오"]):
        return 210
    if any(k in d for k in ["다낭", "나트랑", "하노이", "호치민", "푸꾸옥", "방콕", "치앙마이", "푸켓", "세부", "보라카이"]):
        return 300
    if any(k in d for k in ["싱가포르", "발리", "괌", "사이판"]):
        return 360
    return 180

AIRPORT_CODE_MAP = {
    "인천공항": "ICN", "김포공항": "GMP", "김해공항": "PUS", "대구공항": "TAE", "청주공항": "CJJ", "제주공항": "CJU",
    "서울": "SEL", "인천": "ICN", "김포": "GMP", "부산": "PUS", "김해": "PUS", "대구": "TAE", "청주": "CJJ", "제주": "CJU", "제주도": "CJU",
    "오사카": "OSA", "간사이": "KIX", "도쿄": "TYO", "나리타": "NRT", "하네다": "HND",
    "후쿠오카": "FUK", "삿포로": "CTS", "오키나와": "OKA", "나고야": "NGO", "교토": "OSA",
    "타이베이": "TPE", "타이난": "TNN", "가오슝": "KHH", "대만": "TPE",
    "홍콩": "HKG", "마카오": "MFM",
    "방콕": "BKK", "치앙마이": "CNX", "푸켓": "HKT",
    "다낭": "DAD", "나트랑": "CXR", "하노이": "HAN", "호치민": "SGN", "푸꾸옥": "PQC",
    "싱가포르": "SIN", "세부": "CEB", "보라카이": "MPH", "발리": "DPS",
    "괌": "GUM", "사이판": "SPN",
    "파리": "PAR", "런던": "LON", "로마": "ROM", "바르셀로나": "BCN", "프라하": "PRG",
    "뉴욕": "NYC", "LA": "LAX", "하와이": "HNL", "시드니": "SYD",
}

def _to_airport_code(city_name):
    c = str(city_name).strip()
    if c in AIRPORT_CODE_MAP:
        return AIRPORT_CODE_MAP[c]
    for k, v in AIRPORT_CODE_MAP.items():
        if k in c:
            return v
    return c

def build_flight_links(origin, dest, dep_date, ret_date, depart_time, return_time, guests, cabin_class, ret_origin=None, ret_dest=None):
    """출발 시간/복귀 시간에 맞춘 가는 편 3편 + 오는 편 3편 추천 및 예약 링크 생성"""
    trip_cabin = "b" if "비즈니스" in cabin_class else "y"
    cabin_en = "Business" if "비즈니스" in cabin_class else "Economy"
    d1, d2 = dep_date.strftime("%Y-%m-%d"), ret_date.strftime("%Y-%m-%d")
    dur = _est_flight_duration_min(dest)

    dep_base = depart_time.hour * 60 + depart_time.minute
    ret_base = return_time.hour * 60 + return_time.minute

    outbound_offsets = [0, 45, 95]
    outbound_tags = ["정각 출발", "여유 출발", "가성비 추천"]
    return_offsets = [0, 50, 105]
    return_tags = ["정각 복귀", "알찬 마무리", "늦은 복귀"]

    airlines = (
        ["대한항공/아시아나", "진에어/티웨이", "제주항공/에어서울"]
        if any(k in str(dest) for k in ["오사카", "도쿄", "후쿠오카", "삿포로", "제주", "타이베이"])
        else ["대한항공/아시아나", "티웨이/진에어", "현지 국적기"]
    )

    ret_city = ret_origin if ret_origin else dest
    ret_arr_city = ret_dest if ret_dest else origin
    o_code = _to_airport_code(origin)
    d_code = _to_airport_code(dest)
    r_code = _to_airport_code(ret_city)
    ra_code = _to_airport_code(ret_arr_city)
    trip_out_url = (
        f"https://kr.trip.com/flights/showfarefirst?dcity={urllib.parse.quote(o_code)}"
        f"&acity={urllib.parse.quote(d_code)}&ddate={d1}&rdate={d2}"
        f"&triptype=rt&class={trip_cabin}&quantity={guests}"
        f"&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}"
    )
    trip_ret_url = (
        f"https://kr.trip.com/flights/showfarefirst?dcity={urllib.parse.quote(r_code)}"
        f"&acity={urllib.parse.quote(ra_code)}&ddate={d2}"
        f"&triptype=ow&class={trip_cabin}&quantity={guests}"
        f"&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}"
    )
    agoda_url = f"https://www.agoda.com/ko-kr/flights?cid={PARTNER_IDS['agoda_cid']}"
    q_out = urllib.parse.quote(f"Flights from {origin} to {dest} on {d1} returning {d2} {cabin_en} {guests} adults")
    q_ret = urllib.parse.quote(f"Flights from {ret_city} to {ret_arr_city} on {d2} {cabin_en} {guests} adults")

    outbound = []
    for idx, (off, tag) in enumerate(zip(outbound_offsets, outbound_tags)):
        s_min = dep_base + off
        e_min = s_min + dur
        outbound.append({
            "label": f"{idx+1}편 · {_fmt_hhmm(s_min)} 출발 → {_fmt_hhmm(e_min)} 도착",
            "desc": f"{origin} → {dest} · 약 {dur//60}시간 {dur%60}분 · {airlines[idx]} · {tag}",
            "url": trip_out_url if idx != 2 else f"https://www.google.com/travel/flights?q={q_out}",
            "agoda_url": agoda_url,
        })

    inbound = []
    for idx, (off, tag) in enumerate(zip(return_offsets, return_tags)):
        s_min = ret_base + off
        e_min = s_min + dur
        inbound.append({
            "label": f"{idx+1}편 · {_fmt_hhmm(s_min)} 출발 → {_fmt_hhmm(e_min)} 도착",
            "desc": f"{ret_city} → {ret_arr_city} · 약 {dur//60}시간 {dur%60}분 · {airlines[idx]} · {tag}",
            "url": trip_ret_url if idx != 2 else f"https://www.google.com/travel/flights?q={q_ret}",
            "agoda_url": agoda_url,
        })

    return {
        "outbound": outbound,
        "inbound": inbound,
        "summary_links": [
            {"name": f"[트립닷컴] {origin} ↔ {dest} ({cabin_class}) 전체 실시간 특가", "url": trip_out_url},
            {"name": f"[아고다] {origin} ↔ {dest} ({cabin_class}) 항공+숙소 비교", "url": agoda_url},
            {"name": f"[구글 플라이트] {cabin_en} 최저가 달력", "url": f"https://www.google.com/travel/flights?q={q_out}"},
        ],
    }

# ==========================================
# 3. Google Places API (API 키 방식) 수집
# ==========================================
THEME_PARK_COST_TABLE = [
    (["유니버설 스튜디오", "유니버셜 스튜디오", "usj", "universal studios"], 105000),
    (["디즈니랜드", "디즈니씨", "디즈니", "disneyland", "disneysea"], 105000),
    (["해리포터 스튜디오", "워너브라더스"], 70000),
    (["에버랜드", "롯데월드", "서울랜드"], 68000),
    (["레고랜드", "산리오 퓨로랜드", "후지큐"], 65000),
]

DINNER_SPLURGE_KEYWORDS = [
    "야키니쿠", "와규", "고기", "구이", "삼겹살", "소고기", "한우", "갈비", "곱창", "대창",
    "횟집", "회", "사시미", "오마카세", "해산물", "킹크랩", "대게", "참치", "장어", "우나기",
    "이자카야", "야키토리", "술집", "바", "호프", "포차", "선술집", "펍", "izakaya", "yakiniku",
]

FREE_SPOT_KEYWORDS = [
    "상점가", "시장", "야시장", "아케이드", "공원", "신사", "사찰", "거리", "광장", "해변", "기념품", "돈키호테", "로프트", "무인양품", "칼디", "드럭스토어", "백화점", "쇼핑몰",
]

def estimate_place_cost(name_text, cat_text="", keyword_text="", price_level="", slot_hint=""):
    """보수적(예산을 넉넉히 잡는 방향)으로 1인 예상 비용 산정"""
    t = f"{name_text} {cat_text} {keyword_text}".lower()

    # 1) 테마파크 (검색가 반영 보수적 단가)
    for kws, park_cost in THEME_PARK_COST_TABLE:
        if any(k.lower() in t for k in kws):
            return park_cost

    # 2) 전망대 / 아쿠아리움 / 수족관 / 박물관 / 미술관
    if any(k in t for k in ["전망대", "타워", "아쿠아리움", "수족관", "해유관", "박물관", "미술관", "동물원", "스파", "온천"]):
        return 30000

    # 3) 무료 방문지 / 쇼핑 (기념품·쇼핑 비용은 예산에서 별도 제외)
    if any(k in t for k in FREE_SPOT_KEYWORDS) and not any(k in t for k in ["식당", "맛집", "레스토랑", "이자카야", "야키니쿠"]):
        return 0

    # 4) 구글 priceLevel 기반 기본값 (보수적 상향)
    cost_map = {
        "PRICE_LEVEL_FREE": 0,
        "PRICE_LEVEL_INEXPENSIVE": 18000,
        "PRICE_LEVEL_MODERATE": 35000,
        "PRICE_LEVEL_EXPENSIVE": 65000,
        "PRICE_LEVEL_VERY_EXPENSIVE": 110000,
    }
    base = cost_map.get(price_level, None)

    # 5) 카페 / 디저트
    if any(k in t for k in ["카페", "커피", "베이커리", "디저트", "빵", "킷사"]):
        return base if base is not None else 15000

    # 6) 저녁/술/고기집/횟집/오마카세 등 고단가 식사 보정
    is_splurge = any(k.lower() in t for k in DINNER_SPLURGE_KEYWORDS)
    if is_splurge:
        return max(base or 0, 65000)

    if base is not None:
        return base
    return 28000 if any(k in t for k in ["맛집", "식당", "음식", "레스토랑", "라멘", "초밥", "스시", "덮밥", "우동"]) else 20000

def get_api_key():
    if "GOOGLE_PLACES_API_KEY" in st.secrets:
        return st.secrets["GOOGLE_PLACES_API_KEY"]
    return os.environ.get("GOOGLE_PLACES_API_KEY", "")

def fetch_custom_keyword_places(city_name, keyword):
    api_key = get_api_key()
    if not api_key:
        return []
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.location,"
            "places.rating,places.userRatingCount,places.primaryTypeDisplayName,"
            "places.priceLevel,places.editorialSummary"
        ),
    }
    cost_map = {"PRICE_LEVEL_FREE": 0, "PRICE_LEVEL_INEXPENSIVE": 12000, "PRICE_LEVEL_MODERATE": 25000, "PRICE_LEVEL_EXPENSIVE": 45000, "PRICE_LEVEL_VERY_EXPENSIVE": 80000}
    q = f"{city_name} {keyword}".strip()
    payload = {"textQuery": q, "languageCode": "ko", "maxResultCount": 5}
    res = requests.post(url, headers=headers, json=payload, timeout=15)
    if not res.ok:
        return []
    results = []
    for p in res.json().get("places", []):
        name = p.get("displayName", {}).get("text", "이름 없음")
        loc = p.get("location", {})
        rating = float(p.get("rating", 0.0))
        review_count = int(p.get("userRatingCount", 0))
        cat = p.get("primaryTypeDisplayName", {}).get("text", keyword)
        cost = estimate_place_cost(name, cat, keyword, p.get("priceLevel", ""))
        score = round(rating * math.log10(review_count + 1), 3) if review_count > 0 else 0.0
        summary = p.get("editorialSummary", {}).get("text", "")
        results.append({
            "city": city_name, "name": name, "lat": loc.get("latitude"), "lon": loc.get("longitude"),
            "cat": cat, "rating": rating, "review_count": review_count, "score": score,
            "cost": cost, "time": "90분", "query_tag": q, "summary": summary,
            "is_custom": True, "custom_kw": keyword,
        })
    return results

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_recommended_hotels(city_name, tier_name, center_lat, center_lon, max_count=5):
    api_key = get_api_key()
    tier = HOTEL_TIERS.get(tier_name, {"query": "호텔"})
    hotels = []
    if api_key:
        url = "https://places.googleapis.com/v1/places:searchText"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.location,"
                "places.rating,places.userRatingCount,places.formattedAddress"
            ),
        }
        q = f"{city_name} {tier['query']}".strip()
        payload = {
            "textQuery": q,
            "languageCode": "ko",
            "maxResultCount": max_count,
            "locationBias": {
                "circle": {
                    "center": {"latitude": float(center_lat), "longitude": float(center_lon)},
                    "radius": 5000.0,
                }
            },
        }
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=15)
            if res.ok:
                for p in res.json().get("places", [])[:max_count]:
                    loc = p.get("location", {})
                    if "latitude" not in loc or "longitude" not in loc:
                        continue
                    hotels.append({
                        "name": p.get("displayName", {}).get("text", f"{city_name} 추천 숙소"),
                        "lat": float(loc["latitude"]),
                        "lon": float(loc["longitude"]),
                        "rating": float(p.get("rating", 0.0)),
                        "review_count": int(p.get("userRatingCount", 0)),
                        "address": p.get("formattedAddress", ""),
                    })
        except Exception:
            pass

    if not hotels:
        hotels.append({
            "name": f"{city_name} 중심 추천 {tier_name}",
            "lat": float(center_lat),
            "lon": float(center_lon),
            "rating": 4.5,
            "review_count": 0,
            "address": f"{city_name} 도심 기준 위치",
        })
    return hotels

def build_single_hotel_links(hotel_name, city, check_in, check_out, guests, rooms):
    q_hotel = urllib.parse.quote(f"{hotel_name} {city}")
    ci, co = check_in.strftime("%Y-%m-%d"), check_out.strftime("%Y-%m-%d")
    return [
        {"name": "아고다 예약 ↗", "url": f"https://www.agoda.com/ko-kr/search?textToSearch={q_hotel}&checkIn={ci}&checkOut={co}&adults={guests}&rooms={rooms}&cid={PARTNER_IDS['agoda_cid']}"},
        {"name": "트립닷컴 예약 ↗", "url": f"https://kr.trip.com/hotels/list?keyword={q_hotel}&checkin={ci}&checkout={co}&adult={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}"},
        {"name": "구글 호텔 비교 ↗", "url": f"https://www.google.com/travel/hotels?q={q_hotel}"},
    ]

def fetch_and_save_city(city_name):
    api_key = get_api_key()
    if not api_key:
        raise ValueError("Streamlit Secrets에 GOOGLE_PLACES_API_KEY가 등록되어 있지 않습니다.")

    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.location,"
            "places.rating,places.userRatingCount,places.primaryTypeDisplayName,"
            "places.priceLevel,places.editorialSummary"
        ),
    }
    cost_map = {"PRICE_LEVEL_FREE": 0, "PRICE_LEVEL_INEXPENSIVE": 12000, "PRICE_LEVEL_MODERATE": 25000, "PRICE_LEVEL_EXPENSIVE": 45000, "PRICE_LEVEL_VERY_EXPENSIVE": 80000}

    if os.path.exists(DATA_FILE):
        existing_df = pd.read_csv(DATA_FILE)
        seen_keys = set(zip(existing_df["city"].astype(str), existing_df["name"].astype(str)))
        rows = existing_df.to_dict("records")
    else:
        seen_keys = set()
        rows = []

    new_count = 0
    for tpl in QUERY_TEMPLATES:
        q = tpl.format(city=city_name)
        res = requests.post(url, headers=headers, json={"textQuery": q, "languageCode": "ko", "maxResultCount": 20}, timeout=15)
        if not res.ok:
            st.error(f"구글 API 상세 오류 ({q}): {res.text}")
            res.raise_for_status()
        for p in res.json().get("places", []):
            name = p.get("displayName", {}).get("text", "이름 없음")
            if (city_name, name) in seen_keys:
                continue
            seen_keys.add((city_name, name))
            loc = p.get("location", {})
            rating = float(p.get("rating", 0.0))
            review_count = int(p.get("userRatingCount", 0))
            cat = p.get("primaryTypeDisplayName", {}).get("text", "명소")
            cost = estimate_place_cost(name, cat, q, p.get("priceLevel", ""))
            score = round(rating * math.log10(review_count + 1), 3) if review_count > 0 else 0.0
            summary = p.get("editorialSummary", {}).get("text", "")
            rows.append({
                "city": city_name, "name": name, "lat": loc.get("latitude"), "lon": loc.get("longitude"),
                "cat": cat, "rating": rating, "review_count": review_count, "score": score,
                "cost": cost, "time": "90분", "query_tag": q, "summary": summary,
            })
            new_count += 1

    if rows:
        df = pd.DataFrame(rows)
        df = df.sort_values(by=["city", "score"], ascending=[True, False]).reset_index(drop=True)
        df["rank"] = df.groupby("city").cumcount() + 1
        df.to_csv(DATA_FILE, index=False, encoding="utf-8-sig")
        load_data.clear()
    return new_count

@st.cache_data
def load_data():
    if os.path.exists(DATA_FILE):
        return pd.read_csv(DATA_FILE)
    return pd.DataFrame()

# ==========================================
# 4. Step 1: 여행 조건 입력 화면
# ==========================================
if "show_results" not in st.session_state:
    st.session_state.show_results = False
if "active_city" not in st.session_state:
    st.session_state.active_city = None
if "stopover_count" not in st.session_state:
    st.session_state.stopover_count = 0
if "custom_option_count" not in st.session_state:
    st.session_state.custom_option_count = 1
if "souvenir_option_count" not in st.session_state:
    st.session_state.souvenir_option_count = 1
if "custom_items_resolved" not in st.session_state:
    st.session_state.custom_items_resolved = []
if "souvenir_items_resolved" not in st.session_state:
    st.session_state.souvenir_items_resolved = []
if "excluded_places" not in st.session_state:
    st.session_state.excluded_places = {}
if "edit_course_mode" not in st.session_state:
    st.session_state.edit_course_mode = False
if "route_segments" not in st.session_state:
    st.session_state.route_segments = []
if "day_cities_map" not in st.session_state:
    st.session_state.day_cities_map = []
if "day_move_times_map" not in st.session_state:
    st.session_state.day_move_times_map = []

st.title("✈️ AI 여행 동선 & 예산 플래너")
st.caption("최단거리 2-opt 최적화 **1안/2안/3안 비교 지도** · **다중 필수 키워드 & 기념품샵 설정** · **동일 메뉴 중복 제거**")

df_all = load_data()
saved_cities = sorted(df_all["city"].dropna().unique().tolist()) if not df_all.empty else []

with st.container(border=True):
    st.subheader("1️⃣ 출발지 · 목적지(경유지) & 일정")
    r1c1, r1c2 = st.columns(2)
    with r1c1:
        origin_city = st.text_input("🛫 출발 공항 (예: 인천공항, 김포공항, 김해공항)", value="인천공항").strip()
    with r1c2:
        dest_city = st.text_input(
            "🛬 주요 목적지 (첫 번째 도시)",
            value="",
            placeholder="예: 오사카, 도쿄, 후쿠오카",
        ).strip()

    if saved_cities:
        st.caption(f"💾 저장된 도시: {', '.join(saved_cities)}")

    has_stopover = st.session_state.stopover_count > 0
    d1c1, d1c2, d1c3, d1c4 = st.columns([1.2, 0.9, 1.2, 0.9])
    with d1c1:
        start_date = st.date_input("📅 출발일", value=datetime.date.today() + datetime.timedelta(days=14))
    with d1c2:
        depart_time = st.time_input("🕘 출발 시간", value=datetime.time(9, 0))
    with d1c3:
        first_leg_end_label = "📅 다음 도시 이동일" if has_stopover else "📅 복귀일"
        first_end_date = st.date_input(
            first_leg_end_label,
            value=max(start_date + datetime.timedelta(days=2), start_date),
            min_value=start_date,
            key="first_leg_end_date",
        )
    with d1c4:
        if has_stopover:
            first_move_time = st.time_input("🕙 이동 시간", value=datetime.time(10, 0), key="first_move_time")
        else:
            return_time = st.time_input("🕕 복귀 시간", value=datetime.time(18, 0), key="main_return_time")

    stopover_inputs = []
    prev_leg_end = first_end_date
    for sv_i in range(st.session_state.stopover_count):
        is_last_stop = (sv_i == st.session_state.stopover_count - 1)
        st.markdown(f"<div style='margin-top:6px;font-size:13px;font-weight:600;color:#4b5563;'>➕ 경유지 #{sv_i+1}</div>", unsafe_allow_html=True)
        sc_c1, sc_c2, sc_c3, sc_c4 = st.columns([1.3, 1.1, 1.1, 0.9])
        with sc_c1:
            sv_city = st.text_input(
                f"🏙️ 경유지 #{sv_i+1} 도시",
                value="",
                key=f"stopover_city_{sv_i}",
                placeholder="예: 교토, 고베, 유후인",
            ).strip()
        with sc_c2:
            # 이전 구간의 다음 도시 이동일이 바뀔 때마다 즉시 동기화
            sv_start_key = f"stopover_start_{sv_i}"
            st.session_state[sv_start_key] = prev_leg_end
            st.date_input(
                "📅 출발일 (자동 연동)",
                value=prev_leg_end,
                disabled=True,
                key=sv_start_key,
            )
        with sc_c3:
            sv_end_label = "📅 최종 복귀일" if is_last_stop else "📅 다음 도시 이동일"
            sv_end_key = f"stopover_end_{sv_i}"
            # 이전 이동일이 바뀌어 기존 종료일보다 늦어지면 자동으로 함께 밀어줌
            cur_sv_end = st.session_state.get(sv_end_key, prev_leg_end + datetime.timedelta(days=1))
            if cur_sv_end < prev_leg_end:
                st.session_state[sv_end_key] = prev_leg_end + datetime.timedelta(days=1)
            sv_end = st.date_input(
                sv_end_label,
                min_value=prev_leg_end,
                key=sv_end_key,
            )
        with sc_c4:
            if is_last_stop:
                return_time = st.time_input("🕕 최종 복귀 시간", value=datetime.time(18, 0), key="final_return_time")
            else:
                st.time_input("🕙 이동 시간", value=datetime.time(10, 0), key=f"stopover_move_time_{sv_i}")
        stopover_inputs.append({"city": sv_city, "start": prev_leg_end, "end": sv_end})
        prev_leg_end = sv_end

    end_date = prev_leg_end
    sb_add_c, sb_del_c, _ = st.columns([1.2, 1.2, 2])
    with sb_add_c:
        if st.button("➕ 경유지 추가", key="btn_add_stopover", use_container_width=True):
            st.session_state.stopover_count += 1
            st.rerun()
    with sb_del_c:
        if st.button("➖ 경유지 제거", key="btn_del_stopover", disabled=(st.session_state.stopover_count <= 0), use_container_width=True):
            st.session_state.stopover_count = max(0, st.session_state.stopover_count - 1)
            st.rerun()

    # 복귀 시 이용 공항(귀국) - 기본값은 출발 공항과 자동 연동, 체크박스 해제/선택으로 변경 가능
    change_return_ap = st.checkbox("✈️ 복귀 시 이용 공항(귀국)을 출발 공항과 다르게 설정", value=False, key="chk_change_return_ap")
    if change_return_ap:
        return_airport_city = st.text_input(
            "🛬 복귀 시 이용 공항 (예: 김포공항, 인천공항, 김해공항)",
            value=origin_city,
            key="custom_return_airport",
        ).strip() or origin_city
    else:
        return_airport_city = origin_city
        st.caption(f"🛬 복귀 시 이용 공항 (출발 공항 자동 연동): **{return_airport_city}**")

    nights = max(0, (end_date - start_date).days)
    days = nights + 1
    schedule_label = "당일치기 (0박 1일)" if nights == 0 else f"{nights}박 {days}일"
    route_cities = [dest_city] + [s["city"] for s in stopover_inputs if s["city"]]
    return_origin_city = route_cities[-1] if route_cities else dest_city
    route_summary = " → ".join([origin_city] + route_cities + [return_airport_city])

    # 입력 화면(옵션/기념품샵 날짜 선택)에서도 이동일 표시용 일차별 도시 미리 계산
    _preview_segments = [{"city": dest_city, "start": start_date, "end": first_end_date}]
    for _sv in stopover_inputs:
        if _sv["city"]:
            _preview_segments.append({"city": _sv["city"], "start": _sv["start"], "end": _sv["end"]})
    preview_day_cities = []
    for _di in range(days):
        _dt = start_date + datetime.timedelta(days=_di)
        _ac = dest_city
        for _seg in _preview_segments:
            if _seg["start"] <= _dt <= _seg["end"]:
                _ac = _seg["city"]
        preview_day_cities.append(_ac)

    def _day_label_with_move(d_idx, c_map=None, suffix=""):
        cm = c_map if c_map is not None else preview_day_cities
        base = f"{d_idx+1}일차{suffix}"
        if d_idx > 0 and d_idx < len(cm) and cm[d_idx] and cm[d_idx] != cm[d_idx - 1]:
            _is_fl_leg = needs_flight(cm[d_idx - 1], cm[d_idx])
            _mode_tag = "비행기 이동" if _is_fl_leg else "고속철도 이동"
            return f"{base} ({cm[d_idx]} · {_mode_tag})"
        return base
    st.info(f"🗓️ 자동 계산 일정: **{schedule_label}** | **{route_summary}** ({start_date} {depart_time.strftime('%H:%M')} 출발 → {end_date} {return_time.strftime('%H:%M')} 복귀)")

    is_flight = needs_flight(origin_city, dest_city)
    cabin_class = "이코노미"
    if is_flight:
        st.info(f"✈️ **{origin_city} → {dest_city}** 구간은 항공 이동이 포함됩니다. 좌석 등급을 선택해 주세요.")
        cabin_class = st.radio("💺 항공 좌석 등급", ["이코노미", "비즈니스 이상"], horizontal=True)

    st.divider()
    st.subheader("2️⃣ 인원 · 강도 · 이동수단 · 숙소 전략")

    p1, p2 = st.columns(2)
    with p1:
        group_type = st.selectbox("👥 인원 구성", list(GROUP_OPTIONS.keys()))
    with p2:
        num_people = st.number_input("👤 총 인원수 (명)", min_value=1, max_value=30, value=GROUP_OPTIONS[group_type], step=1)

    i1, i2 = st.columns(2)
    INTENSITY_LABELS = {
        "기본": "기본 (하루 4~5곳 · 핵심 명소+식사 균형)",
        "부지런": "부지런 (하루 6~7곳 · 오전부터 야간까지 알차게)",
        "여유": "여유 (하루 3~4곳 · 늦은 시작+휴식 중심)",
    }
    with i1:
        intensity = st.selectbox(
            "⏱️ 하루 일정 강도",
            ["기본", "부지런", "여유"],
            format_func=lambda k: INTENSITY_LABELS.get(k, k),
        )
    with i2:
        transport_mode = st.selectbox("🚗 이동수단 (30분 이하는 도보)", TRANSPORT_OPTIONS)

    h1, h2 = st.columns(2)
    HOTEL_TIER_LABELS = {
        "호텔 (30만원 이상)": "호텔 (30만원 이상 · 2인실 1박 약 30~45만원)",
        "호텔 (30만원 이하)": "호텔 (30만원 이하 · 2인실 1박 약 12~25만원)",
        "모텔": "모텔 (2인실 1박 약 6~10만원)",
        "게스트하우스": "게스트하우스 (2인실/도미토리 1박 약 3~6만원)",
    }
    with h1:
        hotel_tier = st.selectbox(
            "🏨 숙소 등급 (2인실 1박 기준)",
            list(HOTEL_TIERS.keys()),
            format_func=lambda k: HOTEL_TIER_LABELS.get(k, k),
        )
    with h2:
        hotel_move = st.selectbox("🔄 숙소 이동 옵션", ["고정 숙소 (연박)", "일차별 숙소 이동 (동선 최적화)"])

    st.divider()
    # ==========================================
    # 3️⃣ 필수 테마 · 취향 옵션 (+ 추가 / - 제거, 날짜 중복 체크)
    # ==========================================
    st.subheader("3️⃣ 필수 테마 · 취향 옵션 (동선 반영)")
    allow_repeat_input = st.text_input(
        "🍜 여러 날 중복 허용 음식 (쉼표 구분, 예: 라멘, 초밥)",
        value="",
        placeholder="예: 라멘, 초밥 (비워두면 체크한 날짜 외 중복 자동 제외)",
    )

    custom_option_inputs = []
    for idx in range(st.session_state.custom_option_count):
        with st.container(border=True):
            kw_val = st.text_input(
                f"🎯 필수 키워드 #{idx+1} (예: 치이카와, 라멘, 유니버설 스튜디오)",
                value="",
                key=f"custom_kw_{idx}",
                placeholder="예: 치이카와",
            )
            st.caption("⏰ 방문 시간대 선택 (놀이공원 등 중복 체크 가능)")
            tm_cols = st.columns(len(TIME_SLOTS_OPTIONS))
            selected_times = []
            for t_i, t_name in enumerate(TIME_SLOTS_OPTIONS):
                with tm_cols[t_i]:
                    if st.checkbox(
                        t_name,
                        value=(t_name == "점심" and idx == 0),
                        key=f"custom_time_{idx}_{t_name}",
                    ):
                        selected_times.append(t_name)
            st.caption("📅 방문 날짜 선택 (여러 날 중복 체크 가능)")
            day_cols = st.columns(min(days, 6))
            selected_days = []
            for d_i in range(days):
                with day_cols[d_i % len(day_cols)]:
                    if st.checkbox(
                        _day_label_with_move(d_i),
                        value=(d_i == 0 and idx == 0),
                        key=f"custom_day_{idx}_{d_i}",
                    ):
                        selected_days.append(d_i)
            custom_option_inputs.append({"kw": kw_val.strip(), "times": selected_times, "days": selected_days})

    cb_add, cb_del, _ = st.columns([1, 1, 2])
    with cb_add:
        if st.button("➕ 옵션 추가", key="btn_add_custom_opt", use_container_width=True):
            st.session_state.custom_option_count += 1
            st.rerun()
    with cb_del:
        if st.button("➖ 옵션 제거", key="btn_del_custom_opt", disabled=(st.session_state.custom_option_count <= 1), use_container_width=True):
            st.session_state.custom_option_count = max(1, st.session_state.custom_option_count - 1)
            st.rerun()

    st.divider()
    # ==========================================
    # 4️⃣ 기념품샵 방문 옵션 (여러 날 / 날마다 위치 선택)
    # ==========================================
    st.subheader("4️⃣ 기념품샵 방문 옵션 (동선 반영)")
    visit_souvenir = st.checkbox("🛍️ 기념품샵 들르기", value=False)
    souvenir_option_inputs = []
    if visit_souvenir:
        for s_idx in range(st.session_state.souvenir_option_count):
            with st.container(border=True):
                sc1, sc2 = st.columns([1.2, 2])
                with sc1:
                    s_day_choice = st.selectbox(
                        f"📅 기념품 #{s_idx+1} 날짜",
                        [_day_label_with_move(d_i) for d_i in range(days)],
                        index=min(days - 1, s_idx),
                        key=f"sv_day_{s_idx}",
                    )
                with sc2:
                    s_name = st.text_input(
                        f"🏪 기념품샵 #{s_idx+1} 이름 (비워두면 자동 추천)",
                        value="",
                        key=f"sv_name_{s_idx}",
                        placeholder="예: 돈키호테 도톤보리, 로프트, 칼디, 무인양품",
                    )
                souvenir_option_inputs.append({
                    "day": int(s_day_choice.split("일차")[0]) - 1,
                    "name": s_name.strip(),
                })

        sb_add, sb_del, _ = st.columns([1, 1, 2])
        with sb_add:
            if st.button("➕ 기념품샵 추가", key="btn_add_sv_opt", use_container_width=True):
                st.session_state.souvenir_option_count += 1
                st.rerun()
        with sb_del:
            if st.button("➖ 기념품샵 제거", key="btn_del_sv_opt", disabled=(st.session_state.souvenir_option_count <= 1), use_container_width=True):
                st.session_state.souvenir_option_count = max(1, st.session_state.souvenir_option_count - 1)
                st.rerun()

    if st.button("🚀 맞춤 1안/2안/3안 동선 & 예산 분석", type="primary", use_container_width=True):
        if not dest_city:
            st.warning("목적지 도시 이름을 입력해 주세요.")
        else:
            # 1) 구간별(첫 목적지 + 모든 경유지) 날짜·이동시간 정보 생성
            segments = [
                {
                    "city": dest_city,
                    "start": start_date,
                    "end": first_end_date,
                    "start_time": depart_time,
                }
            ]
            for sv_i, sv_item in enumerate(stopover_inputs):
                if sv_item["city"]:
                    mv_t = first_move_time if sv_i == 0 else st.session_state.get(f"stopover_move_time_{sv_i-1}", datetime.time(10, 0))
                    segments.append({
                        "city": sv_item["city"],
                        "start": sv_item["start"],
                        "end": sv_item["end"],
                        "start_time": mv_t,
                    })

            # 일차별(day_idx: 0 ~ days-1) 담당 도시 및 이동시간 매핑
            day_cities_map = []
            day_move_times_map = []
            for d_i in range(days):
                cur_dt = start_date + datetime.timedelta(days=d_i)
                assigned_city = dest_city
                assigned_time = depart_time
                for seg in segments:
                    if seg["start"] <= cur_dt <= seg["end"]:
                        assigned_city = seg["city"]
                        assigned_time = seg["start_time"]
                day_cities_map.append(assigned_city)
                day_move_times_map.append(assigned_time.strftime("%H:%M"))

            # 2) 모든 방문 도시(첫 목적지 + 경유지) 데이터 실시간 수집
            unique_route_cities = []
            for c_nm in day_cities_map:
                if c_nm and c_nm not in unique_route_cities:
                    unique_route_cities.append(c_nm)

            for c_nm in unique_route_cities:
                if c_nm not in saved_cities:
                    with st.spinner(f"📡 '{c_nm}'의 구글 평점·리뷰·식당 데이터를 실시간 수집 중입니다..."):
                        try:
                            added = fetch_and_save_city(c_nm)
                            st.success(f"'{c_nm}' 장소 {added}개를 새로 수집해 저장했습니다!")
                        except Exception as e:
                            st.error(f"'{c_nm}' 데이터 수집 중 오류가 발생했습니다: {e}")
                            st.stop()

            # 3) 다중 필수 옵션 검색 (해당 날짜의 도시 기준으로 검색)
            resolved_customs = []
            for opt in custom_option_inputs:
                if opt["kw"] and opt["days"]:
                    places_by_day = {}
                    for d_i in opt["days"]:
                        if 0 <= d_i < days:
                            c_for_day = day_cities_map[d_i]
                            with st.spinner(f"🔎 {d_i+1}일차({c_for_day}) 필수 키워드 '{opt['kw']}' 검색 중..."):
                                found = fetch_custom_keyword_places(c_for_day, opt["kw"])
                                if found:
                                    places_by_day[d_i] = found
                    if places_by_day:
                        resolved_customs.append({
                            "kw": opt["kw"],
                            "times": opt["times"],
                            "days": opt["days"],
                            "places_by_day": places_by_day,
                        })

            # 4) 다중 기념품샵 검색 (해당 날짜의 도시 기준으로 검색)
            resolved_souvenirs = []
            if visit_souvenir:
                for s_opt in souvenir_option_inputs:
                    d_i = s_opt["day"]
                    c_for_day = day_cities_map[d_i] if 0 <= d_i < days else dest_city
                    sq = s_opt["name"] if s_opt["name"] else "기념품샵"
                    with st.spinner(f"🛍️ {d_i+1}일차 '{c_for_day} {sq}' 위치를 검색 중입니다..."):
                        s_res = fetch_custom_keyword_places(c_for_day, sq)
                        if s_res:
                            sv_p = s_res[0]
                            sv_p["is_souvenir"] = True
                            sv_p["custom_kw"] = "기념품샵"
                            resolved_souvenirs.append({
                                "day": d_i,
                                "place": sv_p,
                            })

            st.session_state.route_segments = segments
            st.session_state.day_cities_map = day_cities_map
            st.session_state.day_move_times_map = day_move_times_map
            st.session_state.custom_items_resolved = resolved_customs
            st.session_state.souvenir_items_resolved = resolved_souvenirs
            st.session_state.allow_repeat_kws = [k.strip() for k in allow_repeat_input.split(",") if k.strip()]
            st.session_state.active_city = dest_city
            st.session_state.excluded_places[dest_city] = []
            st.session_state.edit_course_mode = False
            st.session_state.show_results = True
            st.rerun()

# ==========================================
# 5. Step 2: 1안/2안/3안 지도 + 일차별 탭 보기 + 카드 리스트
# ==========================================
if st.session_state.show_results and st.session_state.active_city:
    df_all = load_data()
    city = st.session_state.active_city
    city_df = df_all[df_all["city"] == city].copy()

    if "is_custom" not in city_df.columns:
        city_df["is_custom"] = False
        city_df["custom_kw"] = ""
    if "summary" not in city_df.columns:
        city_df["summary"] = ""

    if city_df.empty:
        st.warning(f"'{city}'에 대한 장소 데이터가 없습니다.")
        st.stop()

    city_df["simple_cat"] = city_df.apply(lambda r: classify_simple_cat(r["cat"], r["query_tag"], r["name"]), axis=1)
    city_df["food_subcat"] = city_df.apply(lambda r: detect_food_subcategory(r["name"], r["cat"]) if r["simple_cat"] == "맛집" else "", axis=1)

    def group_priority(row):
        sc, tag = row["simple_cat"], str(row["query_tag"])
        p = 0
        if group_type in ["여자 개인", "친구들(여자)", "커플"] and (sc == "카페" or "소품샵" in tag):
            p -= 2
        elif group_type in ["남자 개인", "친구들(남자)"] and (sc == "맛집" or "야경" in tag or "전망대" in tag):
            p -= 2
        elif group_type in ["어르신 포함 가족", "대가족"] and sc in ("관광지", "맛집"):
            p -= 2
        elif group_type == "자녀 포함 가족" and sc == "관광지":
            p -= 2
        return p

    city_df["pref"] = city_df.apply(group_priority, axis=1)
    slots = INTENSITY_SLOTS[intensity]
    visit_slots = [s for s in slots if "호텔" not in s]
    allow_repeat_kws = st.session_state.get("allow_repeat_kws", [])

    max_day_budget_pp = None

    excl_list = st.session_state.excluded_places.get(city, [])
    filtered_city_df = city_df[~city_df["name"].isin(excl_list)].copy() if excl_list else city_df.copy()
    if filtered_city_df.empty:
        filtered_city_df = city_df.copy()

    # 일차별 도시 매핑 준비 (경유지 이동일·시간 완벽 반영)
    day_cities_map = st.session_state.get("day_cities_map", [])
    if len(day_cities_map) != days:
        day_cities_map = [city] * days

    # 도시별 DataFrame 캐시 준비
    city_dfs = {}
    for c_nm in set(day_cities_map):
        cdf = df_all[df_all["city"] == c_nm].copy()
        if cdf.empty:
            continue
        if "is_custom" not in cdf.columns:
            cdf["is_custom"] = False
            cdf["custom_kw"] = ""
        if "summary" not in cdf.columns:
            cdf["summary"] = ""
        cdf["simple_cat"] = cdf.apply(lambda r: classify_simple_cat(r["cat"], r["query_tag"], r["name"]), axis=1)
        cdf["food_subcat"] = cdf.apply(lambda r: detect_food_subcategory(r["name"], r["cat"]) if r["simple_cat"] == "맛집" else "", axis=1)
        cdf["pref"] = cdf.apply(group_priority, axis=1)
        if excl_list:
            sub_cdf = cdf[~cdf["name"].isin(excl_list)].copy()
            cdf = sub_cdf if not sub_cdf.empty else cdf
        city_dfs[c_nm] = cdf

    # 1안/2안/3안: 각 날짜의 담당 도시에 맞춰 동선 생성 (도시가 바뀌는 날 이동 반영)
    all_plans = {}
    for pk in PLAN_STYLES.keys():
        used_names_all = set()
        used_food_all = set()
        buckets = []
        opt_mode = "distance" if pk == "1안 (최단거리 최적화)" else ("top" if pk == "2안 (인기·평점 TOP)" else "balance")
        for d_idx in range(days):
            d_city = day_cities_map[d_idx]
            d_pool = city_dfs.get(d_city, filtered_city_df).copy()
            if opt_mode == "distance":
                d_pool = d_pool.sort_values(by=["score"], ascending=False)
            elif opt_mode == "top":
                d_pool = d_pool.sort_values(by=["score", "review_count"], ascending=[False, False])
            else:
                d_pool = d_pool.sort_values(by=["pref", "score"], ascending=[True, False])
            day_df = build_day_with_strict_slots(
                d_pool, visit_slots, used_names_all, used_food_all,
                allow_repeat_kws, optimize_mode=opt_mode, max_day_budget_pp=max_day_budget_pp,
            )
            buckets.append(day_df)
        all_plans[pk] = buckets

    # 다중 필수 옵션: 사용자가 체크한 날짜의 도시에 맞춰 정확히 삽입 (3안 모두 반영)
    resolved_customs = st.session_state.get("custom_items_resolved", [])
    for opt in resolved_customs:
        kw = opt["kw"]
        c_times = opt.get("times", [opt.get("time", "점심")])
        c_time_label = "/".join(c_times) if c_times else "자동"
        target_days = opt["days"]
        places_by_day = opt.get("places_by_day", {})
        for p_idx, target_d in enumerate(target_days):
            if not (0 <= target_d < days):
                continue
            places_pool = places_by_day.get(target_d, opt.get("places", []))
            if not places_pool:
                continue
            chosen = dict(places_pool[p_idx % len(places_pool)])
            chosen["simple_cat"] = classify_simple_cat(chosen.get("cat", ""), chosen.get("query_tag", ""), chosen.get("name", ""))
            chosen["food_subcat"] = detect_food_subcategory(chosen.get("name", ""), chosen.get("cat", "")) if chosen["simple_cat"] == "맛집" else ""
            chosen["slot_name"] = f"필수 ({kw} · {c_time_label})"
            chosen["is_custom"] = True
            chosen["custom_kw"] = kw
            chosen_df = pd.DataFrame([chosen])
            for pk in all_plans.keys():
                cur_chunk = all_plans[pk][target_d]
                if not cur_chunk.empty and chosen["name"] in cur_chunk["name"].values:
                    continue
                all_plans[pk][target_d] = insert_by_time(cur_chunk, chosen_df, c_times)

    # 다중 기념품샵: 각 날짜에 삽입 후 2-opt 최단동선 재정렬
    resolved_souvenirs = st.session_state.get("souvenir_items_resolved", [])
    for s_item in resolved_souvenirs:
        sv_day = s_item["day"]
        sv_place = s_item["place"]
        if sv_place is None or not (0 <= sv_day < days):
            continue
        sv_row = dict(sv_place)
        sv_row["simple_cat"] = "관광지"
        sv_row["food_subcat"] = ""
        sv_row["slot_name"] = "기념품 쇼핑"
        sv_row["is_custom"] = True
        sv_row["custom_kw"] = "기념품샵"
        sv_df = pd.DataFrame([sv_row])
        for pk in all_plans.keys():
            cur_chunk = all_plans[pk][sv_day]
            if cur_chunk.empty:
                all_plans[pk][sv_day] = sv_df.copy()
            elif sv_place["name"] not in cur_chunk["name"].values:
                merged = pd.concat([cur_chunk, sv_df], ignore_index=True)
                merged = optimize_tsp_2opt(merged)
                merged["slot_name"] = [
                    "기념품 쇼핑" if r["name"] == sv_place["name"] else r["slot_name"]
                    for _, r in merged.iterrows()
                ]
                all_plans[pk][sv_day] = merged

    # 점심/저녁 식사 누락 방지 (놀이공원 등 오전/점심/오후 내부 식사 해결 제외) + 저녁/테마파크 비용 보수적 보정
    for pk in all_plans.keys():
        for d_idx in range(days):
            d_city = day_cities_map[d_idx] if d_idx < len(day_cities_map) else city
            d_pool = city_dfs.get(d_city, filtered_city_df)
            if d_idx < len(all_plans[pk]) and not all_plans[pk][d_idx].empty:
                df_d = ensure_lunch_and_dinner(all_plans[pk][d_idx], d_pool, allow_repeat_kws)
                for r_i, r_row in df_d.iterrows():
                    nm_s = str(r_row.get("name", ""))
                    cat_s = str(r_row.get("cat", ""))
                    slot_s = str(r_row.get("slot_name", ""))
                    cur_c = int(r_row.get("cost", 0))
                    # 기존 places.csv에 15,000원으로 잘못 저장된 테마파크 가격 즉시 보정
                    new_c = estimate_place_cost(nm_s, cat_s, str(r_row.get("custom_kw", "")), "", slot_s)
                    if any(k in f"{nm_s} {cat_s}".lower() for k in ["유니버설", "유니버셜", "디즈니", "해리포터", "에버랜드", "롯데월드", "usj"]):
                        df_d.at[r_i, "cost"] = max(cur_c, new_c)
                    # 저녁 식사는 술·안주·고기/회 등 보수적으로 최소 55,000원 ~ 65,000원 반영
                    elif "저녁" in slot_s and str(r_row.get("simple_cat", "")) == "맛집":
                        is_spl = any(k.lower() in f"{nm_s} {cat_s}".lower() for k in DINNER_SPLURGE_KEYWORDS)
                        df_d.at[r_i, "cost"] = max(cur_c, 65000 if is_spl else 55000)
                all_plans[pk][d_idx] = df_d

    st.markdown("---")
    st.subheader(f"📊 {city} 최적화 루트 비교 ({group_type} {int(num_people)}명 · {schedule_label} · {intensity})")

    if "plan_choice" not in st.session_state or st.session_state.plan_choice not in PLAN_STYLES:
        st.session_state.plan_choice = list(PLAN_STYLES.keys())[0]
    plan_choice = st.session_state.plan_choice

    _day_view_opts = ["전체 일차 보기"] + [_day_label_with_move(d, day_cities_map, suffix=" 보기") for d in range(days)]
    day_view = st.radio("📅 일차 필터 (예산 · 이동거리 · 이동시간 연동)", _day_view_opts, horizontal=True)
    visible_days = list(range(days)) if day_view == "전체 일차 보기" else [int(day_view.split("일차")[0]) - 1]
    active_buckets = all_plans[plan_choice]

    # 지역(도시)별 추천 호텔 TOP 5 조회 (경유지가 생기면 연박 설정이어도 도시별로 호텔 분리)
    unique_stay_cities = []
    for c_nm in day_cities_map:
        if c_nm and c_nm not in unique_stay_cities:
            unique_stay_cities.append(c_nm)

    rec_hotels_by_city = {}
    selected_hotel_by_city = {}
    if nights > 0:
        for c_nm in unique_stay_cities:
            _c_chunks = [active_buckets[d_i] for d_i in range(days) if d_i < len(day_cities_map) and day_cities_map[d_i] == c_nm and not active_buckets[d_i].empty]
            if _c_chunks:
                _c_df_pts = pd.concat(_c_chunks, ignore_index=True)
                _clat, _clon = float(_c_df_pts["lat"].mean()), float(_c_df_pts["lon"].mean())
            elif c_nm in city_dfs and not city_dfs[c_nm].empty:
                _clat, _clon = float(city_dfs[c_nm]["lat"].mean()), float(city_dfs[c_nm]["lon"].mean())
            else:
                _clat, _clon = float(city_df["lat"].mean()), float(city_df["lon"].mean())

            c_hotels = fetch_recommended_hotels(c_nm, hotel_tier, _clat, _clon, max_count=5)
            rec_hotels_by_city[c_nm] = c_hotels

            c_h_key = f"sel_hotel_{c_nm}_{hotel_tier}"
            if c_h_key not in st.session_state or st.session_state[c_h_key] >= len(c_hotels):
                st.session_state[c_h_key] = 0
            selected_hotel_by_city[c_nm] = c_hotels[st.session_state[c_h_key]] if c_hotels else None

    _active_display_city = day_cities_map[visible_days[0]] if (day_view != "전체 일차 보기" and visible_days and visible_days[0] < len(day_cities_map)) else city
    selected_hotel = selected_hotel_by_city.get(_active_display_city)

    day_summaries = []
    total_dist_km, total_move_min, move_cost_per_person, food_act_per_person = 0.0, 0, 0, 0
    for d, chunk in enumerate(active_buckets):
        d_city_cur = day_cities_map[d] if d < len(day_cities_map) else city
        d_hotel = selected_hotel_by_city.get(d_city_cur)
        d_dist, d_min, d_cost, d_food_pp, legs = 0.0, 0, 0, 0, []
        if not chunk.empty:
            _non_sv = chunk[chunk.get("custom_kw", "") != "기념품샵"] if "custom_kw" in chunk.columns else chunk
            d_food_pp = int(_non_sv["cost"].sum()) if not _non_sv.empty else 0
            food_act_per_person += d_food_pp
            for i in range(len(chunk)):
                if i == 0:
                    if d_hotel is not None:
                        dk_h = haversine_km(d_hotel["lat"], d_hotel["lon"], chunk.iloc[0]["lat"], chunk.iloc[0]["lon"])
                        lm_h, lmode_h, lfare_h = estimate_leg(dk_h, transport_mode)
                        d_dist += dk_h
                        d_min += lm_h
                        d_cost += lfare_h
                        legs.append((lm_h, lmode_h, lfare_h))
                    else:
                        legs.append((0, "출발", 0))
                else:
                    p1, p2 = chunk.iloc[i - 1], chunk.iloc[i]
                    dk = haversine_km(p1["lat"], p1["lon"], p2["lat"], p2["lon"])
                    lm, lmode, lfare = estimate_leg(dk, transport_mode)
                    d_dist += dk
                    d_min += lm
                    d_cost += lfare
                    legs.append((lm, lmode, lfare))
            if d_hotel is not None:
                dk_end = haversine_km(chunk.iloc[-1]["lat"], chunk.iloc[-1]["lon"], d_hotel["lat"], d_hotel["lon"])
                lm_end, lmode_end, lfare_end = estimate_leg(dk_end, transport_mode)
                d_dist += dk_end
                d_min += lm_end
                d_cost += lfare_end
                legs.append((lm_end, lmode_end, lfare_end))
        total_dist_km += d_dist
        total_move_min += d_min
        move_cost_per_person += d_cost
        d_local_total = d_food_pp * int(num_people) + (d_cost * int(num_people) if transport_mode != "자차/렌트" else d_cost)
        day_summaries.append({"dist": d_dist, "min": d_min, "legs": legs, "food_pp": d_food_pp, "move_pp": d_cost, "local_total": d_local_total})

    rooms_needed = max(1, math.ceil(int(num_people) / 2))
    total_food_act = food_act_per_person * int(num_people)
    total_move_cost = (move_cost_per_person * int(num_people)) if transport_mode != "자차/렌트" else move_cost_per_person
    local_total = total_food_act + total_move_cost

    _pp_total = int(round(local_total / max(1, int(num_people))))
    m1, m2, m3 = st.columns([1.3, 0.9, 0.9])
    if day_view == "전체 일차 보기":
        with m1:
            st.metric(f"예상 현지 예산 ({int(num_people)}명)", f"약 {local_total:,}원")
            st.markdown(f"<div style='font-size:12.5px;color:#4b5563;margin-top:-12px;'>(인당 약 {_pp_total:,}원)</div>", unsafe_allow_html=True)
        m2.metric("총 이동거리", f"약 {total_dist_km:.1f}km")
        m3.metric("총 이동시간", f"약 {total_move_min}분")
    else:
        sel_d = visible_days[0]
        ds_sel = day_summaries[sel_d]
        _pp_day = int(round(ds_sel["local_total"] / max(1, int(num_people))))
        with m1:
            st.metric(f"{sel_d+1}일차 예상 현지 예산 ({int(num_people)}명)", f"약 {ds_sel['local_total']:,}원")
            st.markdown(f"<div style='font-size:12.5px;color:#4b5563;margin-top:-12px;'>(인당 약 {_pp_day:,}원)</div>", unsafe_allow_html=True)
        m2.metric(f"{sel_d+1}일차 이동거리", f"약 {ds_sel['dist']:.1f}km")
        m3.metric(f"{sel_d+1}일차 이동시간", f"약 {ds_sel['min']}분")
    st.caption("※ 숙박/항공/고속철도/기념품 비용 제외 · 테마파크 등 입장료 예산은 시즌·옵션에 따라 변동될 수 있습니다.")

    st.markdown(f"<div style='font-size:12.5px;color:#6b7280;margin-bottom:4px;'>👇 지도 위에서 <b>1안 · 2안 · 3안</b>을 클릭해 전환하세요 &nbsp;|&nbsp; 현재: <b>{plan_choice}</b> ({PLAN_STYLES[plan_choice]['desc']})</div>", unsafe_allow_html=True)
    p_cols = st.columns(len(PLAN_STYLES))
    for col_ui, (pk, meta) in zip(p_cols, PLAN_STYLES.items()):
        is_sel = (pk == plan_choice)
        btn_label = f"━━ {pk}" if is_sel else f"- - {pk}"
        with col_ui:
            if st.button(
                btn_label,
                key=f"map_plan_btn_{pk}",
                type="primary" if is_sel else "secondary",
                use_container_width=True,
            ):
                st.session_state.plan_choice = pk
                st.rerun()

    if selected_hotel is not None:
        h_info_col, h_chg_col = st.columns([2, 1])
        with h_info_col:
            _rev_txt = f" · 리뷰 {selected_hotel['review_count']:,}개" if selected_hotel['review_count'] > 0 else ""
            st.markdown(
                f"<div style='background:#f0f9ff;border:1px solid #bae6fd;border-radius:10px;padding:10px 14px;margin-top:6px;margin-bottom:6px;'>"
                f"<span style='background:#0284c7;color:#fff;border-radius:50%;padding:2px 6px;font-size:11px;font-weight:700;margin-right:6px;'>숙</span>"
                f"<b>동선 기준 숙소: {selected_hotel['name']}</b>"
                f"<span style='color:#d97706;font-size:12.5px;'> &nbsp;⭐ {selected_hotel['rating']}{_rev_txt}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with h_chg_col:
            with st.popover(f"🏨 {_active_display_city} 호텔 변경 (5곳)", use_container_width=True):
                st.caption("클릭하면 지도 동선과 예약 링크가 즉시 바뀝니다.")
                _cur_city_hotels = rec_hotels_by_city.get(_active_display_city, [])
                _cur_h_key = f"sel_hotel_{_active_display_city}_{hotel_tier}"
                for h_i, h_item in enumerate(_cur_city_hotels):
                    is_cur = (h_i == st.session_state.get(_cur_h_key, 0))
                    h_label = f"{'✅ ' if is_cur else ''}{h_i+1}. {h_item['name']} (⭐{h_item['rating']})"
                    if st.button(h_label, key=f"chg_hotel_btn_{_active_display_city}_{plan_choice}_{h_i}", type="primary" if is_cur else "secondary", use_container_width=True):
                        st.session_state[_cur_h_key] = h_i
                        st.rerun()

    vis_dfs = [active_buckets[d] for d in visible_days if d < len(active_buckets) and not active_buckets[d].empty]
    vis_df = pd.concat(vis_dfs, ignore_index=True) if vis_dfs else pd.concat([c for c in active_buckets if not c.empty], ignore_index=True)
    all_pts_coords = list(zip(vis_df["lat"].astype(float), vis_df["lon"].astype(float)))
    if selected_hotel is not None:
        all_pts_coords.append((float(selected_hotel["lat"]), float(selected_hotel["lon"])))
    center_lat = sum(p[0] for p in all_pts_coords) / max(1, len(all_pts_coords))
    center_lon = sum(p[1] for p in all_pts_coords) / max(1, len(all_pts_coords))
    m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}", attr="Google Maps")

    for pk, buckets in all_plans.items():
        if pk == plan_choice:
            continue
        col = PLAN_STYLES[pk]["color"]
        for d in visible_days:
            if d < len(buckets) and not buckets[d].empty:
                folium.PolyLine(list(zip(buckets[d]["lat"], buckets[d]["lon"])), color=col, weight=2.5, opacity=0.28, dash_array="6, 8", tooltip=f"{pk} · Day {d+1}").add_to(m)

    day_legend_parts = [
        f"<span style='margin-right:10px;'><b style='color:{DAY_COLORS[d % len(DAY_COLORS)]};'>━━</b> {d+1}일차</span>"
        for d in visible_days
    ]
    if resolved_customs or resolved_souvenirs:
        day_legend_parts.append("<span><b style='color:#f59e0b;'>★</b> 필수/기념품</span>")
    st.markdown(
        f"<div class='legend-box' style='margin-top:4px;margin-bottom:6px;'>{''.join(day_legend_parts)}</div>",
        unsafe_allow_html=True,
    )

    for d in visible_days:
        if d >= len(active_buckets) or active_buckets[d].empty:
            continue
        chunk = active_buckets[d]
        day_col = DAY_COLORS[d % len(DAY_COLORS)]
        route_coords = list(zip(chunk["lat"], chunk["lon"]))
        _d_city_map = day_cities_map[d] if d < len(day_cities_map) else city
        _d_hotel_map = selected_hotel_by_city.get(_d_city_map)
        if _d_hotel_map is not None:
            h_coord = (_d_hotel_map["lat"], _d_hotel_map["lon"])
            route_coords = [h_coord] + route_coords + [h_coord]
        folium.PolyLine(route_coords, color=day_col, weight=5, opacity=0.92, tooltip=f"{plan_choice} · {d+1}일차").add_to(m)
        for idx, (_, row) in enumerate(chunk.iterrows(), 1):
            is_cust = bool(row.get("is_custom", False))
            star_prefix = "★" if is_cust else ""
            label = f"{star_prefix}{idx}" if day_view != "전체 일차 보기" else f"{star_prefix}D{d+1}-{idx}"
            w = (34 if is_cust else 26) if day_view != "전체 일차 보기" else (48 if is_cust else 38)
            pin_col = "#c2185b" if is_cust else day_col
            border_col = "#facc15" if is_cust else "white"
            icon_html = f'<div style="background:{pin_col};color:white;border-radius:999px;width:{w}px;height:24px;text-align:center;line-height:22px;font-size:11px;font-weight:700;border:2px solid {border_col};box-shadow:0 1px 4px rgba(0,0,0,.35);">{label}</div>'
            star_title = "★ " if is_cust else ""
            popup_html = f"<b>{star_title}Day {d+1}-{idx}. {row['name']}</b><br>{row['simple_cat']} · {row['slot_name']}<br>⭐ {row['rating']} (리뷰 {int(row['review_count']):,})"
            folium.Marker(location=[row["lat"], row["lon"]], popup=popup_html, icon=folium.DivIcon(html=icon_html)).add_to(m)

    _shown_hotel_cities = set()
    for d in visible_days:
        _dc = day_cities_map[d] if d < len(day_cities_map) else city
        if _dc in _shown_hotel_cities:
            continue
        _dh = selected_hotel_by_city.get(_dc)
        if _dh is not None:
            _shown_hotel_cities.add(_dc)
            h_icon_html = '<div style="background:#0284c7;color:white;border-radius:50%;width:30px;height:30px;text-align:center;line-height:28px;font-size:13px;font-weight:700;border:2px solid white;box-shadow:0 2px 6px rgba(0,0,0,.4);">숙</div>'
            h_popup = f"<b>🏨 {_dc} 숙소(출발/도착): {_dh['name']}</b><br>⭐ {_dh['rating']} (리뷰 {_dh['review_count']:,})"
            folium.Marker(location=[_dh["lat"], _dh["lon"]], popup=h_popup, icon=folium.DivIcon(html=h_icon_html)).add_to(m)

    if len(all_pts_coords) >= 2:
        min_lat = min(p[0] for p in all_pts_coords)
        max_lat = max(p[0] for p in all_pts_coords)
        min_lon = min(p[1] for p in all_pts_coords)
        max_lon = max(p[1] for p in all_pts_coords)
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]], padding=(28, 28))
    elif len(all_pts_coords) == 1:
        m.location = [all_pts_coords[0][0], all_pts_coords[0][1]]
        m.zoom_start = 14

    _hotel_sig = "_".join(str(st.session_state.get(f"sel_hotel_{c}_{hotel_tier}", 0)) for c in unique_stay_cities)
    _map_key = f"trip_map_{plan_choice}_{day_view}_{'_'.join(map(str, visible_days))}_{_hotel_sig}"
    st_folium(m, width=700, height=400, use_container_width=True, returned_objects=[], key=_map_key)

    with st.expander(f"💰 현지 예산 합계 상세 (숙박·항공·고속철도·기념품 비용 제외 총액: {local_total:,}원)", expanded=False):
        cost_rows = [
            {"항목": "식비 · 카페 · 입장료", "1인 기준": f"{food_act_per_person:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_food_act:,}원"},
            {"항목": "현지 교통", "1인 기준": f"{move_cost_per_person:,}원", "수량": "차량 1대" if transport_mode == "자차/렌트" else f"{int(num_people)}명", "합계": f"{total_move_cost:,}원"},
        ]
        st.dataframe(pd.DataFrame(cost_rows), use_container_width=True, hide_index=True)
        st.caption("※ 숙박비, 항공권, 고속철도, 기념품 구매 비용은 위 현지 예산 합계에서 제외되어 있습니다. 아래 검색 링크에서 별도로 확인해 주세요.")

    if is_flight:
        _first_dest = route_cities[0] if route_cities else dest_city
        _last_ret_origin = route_cities[-1] if route_cities else dest_city
        f_data = build_flight_links(origin_city, _first_dest, start_date, end_date, depart_time, return_time, int(num_people), cabin_class, ret_origin=_last_ret_origin, ret_dest=return_airport_city)
        _flight_title = f"{origin_city} → {_first_dest} / {_last_ret_origin} → {return_airport_city}" if (_last_ret_origin != _first_dest or return_airport_city != origin_city) else f"{origin_city} ↔ {_first_dest}"
        with st.container(border=True):
            st.markdown(f"**✈️ [{_flight_title}] {cabin_class} 시간대별 추천 항공편 ({int(num_people)}명)**")
            st.caption(f"출발({depart_time.strftime('%H:%M')} 기준) · 복귀({return_time.strftime('%H:%M')} 기준) 직항 예상 시간대별 3편 추천")

            st.markdown(f"**🛫 가는 편 ({start_date} · {origin_city} → {dest_city})**")
            for fl in f_data["outbound"]:
                c_txt, c_btn = st.columns([3, 1])
                with c_txt:
                    st.markdown(f"**{fl['label']}**")
                    st.markdown(f"<span style='color:#6b7280;font-size:12.5px;'>{fl['desc']}</span>", unsafe_allow_html=True)
                with c_btn:
                    st.link_button("예약 ↗", fl["url"], use_container_width=True)

            st.divider()
            st.markdown(f"**🛬 오는 편 / 복귀 ({end_date} · {return_origin_city} → {return_airport_city})**")
            for fl in f_data["inbound"]:
                c_txt, c_btn = st.columns([3, 1])
                with c_txt:
                    st.markdown(f"**{fl['label']}**")
                    st.markdown(f"<span style='color:#6b7280;font-size:12.5px;'>{fl['desc']}</span>", unsafe_allow_html=True)
                with c_btn:
                    st.link_button("예약 ↗", fl["url"], use_container_width=True)

            st.divider()
            sl_cols = st.columns(len(f_data["summary_links"]))
            for s_col, sl in zip(sl_cols, f_data["summary_links"]):
                with s_col:
                    st.link_button(sl["name"].split("] ")[0] + "]", sl["url"], use_container_width=True)

    if nights > 0 and rec_hotels_by_city:
        for c_nm in unique_stay_cities:
            c_hotels = rec_hotels_by_city.get(c_nm, [])
            if not c_hotels:
                continue
            c_h_key = f"sel_hotel_{c_nm}_{hotel_tier}"
            c_days_idx = [d_i for d_i in range(days) if d_i < len(day_cities_map) and day_cities_map[d_i] == c_nm]
            c_ci = start_date + datetime.timedelta(days=min(c_days_idx)) if c_days_idx else start_date
            c_co = start_date + datetime.timedelta(days=max(c_days_idx) + 1) if c_days_idx else end_date
            c_day_lbl = f"{min(c_days_idx)+1}~{max(c_days_idx)+1}일차" if len(c_days_idx) > 1 else f"{c_days_idx[0]+1}일차"

            with st.container(border=True):
                _h_avg = HOTEL_TIERS.get(hotel_tier, {}).get("avg", 0)
                st.markdown(
                    f"**🏨 [{c_nm}] 추천 숙소 TOP {len(c_hotels)}** &nbsp; "
                    f"<span style='color:#6b7280;font-size:12.5px;'>({c_day_lbl} · {c_ci} ~ {c_co} · 2인실 1박 예상 약 {_h_avg:,}원대)</span>",
                    unsafe_allow_html=True,
                )
                for h_i, h_item in enumerate(c_hotels):
                    is_cur = (h_i == st.session_state.get(c_h_key, 0))
                    hc1, hc2, hc3 = st.columns([3, 1, 1])
                    with hc1:
                        badge_cur = " `선택됨`" if is_cur else ""
                        st.markdown(f"**{h_i+1}. {h_item['name']}**{badge_cur} &nbsp; ⭐ {h_item['rating']} ({h_item['review_count']:,})")
                    with hc2:
                        if st.button("동선 적용" if not is_cur else "적용 중", key=f"list_hotel_sel_{c_nm}_{h_i}", type="primary" if is_cur else "secondary", use_container_width=True, disabled=is_cur):
                            st.session_state[c_h_key] = h_i
                            st.rerun()
                    with hc3:
                        h_links = build_single_hotel_links(h_item["name"], c_nm, c_ci, c_co, int(num_people), rooms_needed)
                        st.link_button("예약 ↗", h_links[0]["url"], use_container_width=True)

    ch_left, ch_right = st.columns([4, 1])
    with ch_left:
        st.subheader("🗓️ 날짜별 상세 코스 (대표 메뉴 · 3~4줄 설명 · 예상 비용)")
    with ch_right:
        st.write("")
        edit_label = "✅ 수정 완료" if st.session_state.edit_course_mode else "✏️ 수정"
        if st.button(edit_label, key="toggle_edit_course", type="primary" if st.session_state.edit_course_mode else "secondary", use_container_width=True):
            st.session_state.edit_course_mode = not st.session_state.edit_course_mode
            st.rerun()

    if excl_list:
        ex_c1, ex_c2 = st.columns([4, 1])
        with ex_c1:
            st.caption(f"🚫 제외된 장소 ({len(excl_list)}곳): {', '.join(excl_list)}")
        with ex_c2:
            if st.button("↩️ 제외 초기화", key="reset_excluded_btn", use_container_width=True):
                st.session_state.excluded_places[city] = []
                st.rerun()

    if st.session_state.edit_course_mode:
        with st.container(border=True):
            st.markdown("**제외할 장소를 체크한 뒤 아래 버튼을 누르면 대체 위치로 동선을 다시 짭니다.**")
            to_exclude_now = []
            for d_ed in visible_days:
                if d_ed < len(active_buckets) and not active_buckets[d_ed].empty:
                    st.markdown(f"**{d_ed+1}일차**")
                    for idx_ed, (_, r_ed) in enumerate(active_buckets[d_ed].iterrows(), 1):
                        chk = st.checkbox(
                            f"{idx_ed}. {r_ed['name']} ({r_ed['simple_cat']} · {r_ed['slot_name']})",
                            key=f"excl_chk_{city}_{plan_choice}_{d_ed}_{r_ed['name']}",
                        )
                        if chk:
                            to_exclude_now.append(r_ed["name"])
            if st.button("🔄 제외하고 동선 다시 짜기", key="apply_exclude_rebuild", type="primary", use_container_width=True):
                if to_exclude_now:
                    cur_excl = list(st.session_state.excluded_places.get(city, []))
                    for nm in to_exclude_now:
                        if nm not in cur_excl:
                            cur_excl.append(nm)
                    st.session_state.excluded_places[city] = cur_excl
                    st.session_state.edit_course_mode = False
                    st.rerun()
                else:
                    st.warning("제외할 장소를 하나 이상 체크해 주세요.")

    for d in visible_days:
        if d >= len(active_buckets) or active_buckets[d].empty:
            continue
        chunk = active_buckets[d]
        cur_date = start_date + datetime.timedelta(days=d)
        weekday_kr = ["월", "화", "수", "목", "금", "토", "일"][cur_date.weekday()]
        ds = day_summaries[d]

        _day_city = day_cities_map[d] if d < len(day_cities_map) else city
        _is_move_day = (d > 0 and d < len(day_cities_map) and day_cities_map[d] != day_cities_map[d - 1])
        _prev_city = day_cities_map[d - 1] if _is_move_day else _day_city
        _day_move_times = st.session_state.get("day_move_times_map", [])
        _mv_time_str = _day_move_times[d] if d < len(_day_move_times) else "10:00"
        _is_fl_mv = _is_move_day and needs_flight(_prev_city, _day_city)
        _mv_icon = "✈️" if _is_fl_mv else "🚄"
        _mv_label = "비행기 이동" if _is_fl_mv else "고속철도 이동"
        _move_badge_txt = f"  [{_mv_icon} {_prev_city} → {_day_city} {_mv_time_str} {_mv_label}]" if _is_move_day else ""

        with st.expander(f"● {d+1}일차 · {cur_date.month}/{cur_date.day} ({weekday_kr}) {_day_city} 코스  ·  {len(chunk)}곳{_move_badge_txt}", expanded=True):
            d_hotel = selected_hotel_by_city.get(_day_city)
            h_display = d_hotel["name"] if d_hotel is not None else hotel_tier
            gmap_pts = []
            if d == 0 and is_flight:
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>비</div><div><b>항공 출발 ({depart_time.strftime('%H:%M')} · {origin_city} → {_day_city})</b> <span style='color:#6b7280;font-size:12px;'>(수속 여유 있게 도착 권장 · 현지 도착 후 숙소 짐 보관)</span></div></div>", unsafe_allow_html=True)
            if _is_move_day:
                _prev_hotel = selected_hotel_by_city.get(_prev_city)
                _prev_h_name = _prev_hotel["name"] if _prev_hotel is not None else f"{_prev_city} 숙소"
                _tr_opts = get_intercity_transit_options(_prev_city, _day_city)
                _tr_txt = " / ".join(_tr_opts)
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0f766e;'>출</div><div><b>{_prev_h_name} 체크아웃 & 출발</b> <span style='color:#6b7280;font-size:12px;'>({_mv_time_str} · {_prev_city} → {_day_city} 이동)</span></div></div>", unsafe_allow_html=True)
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#6366f1;'>교</div><div><b>지역 이동 추천 교통편</b> <span style='color:#6b7280;font-size:12px;'>({_tr_txt})</span></div></div>", unsafe_allow_html=True)
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#d97706;'>짐</div><div><b>{h_display} 짐 맡기기 (얼리 드롭)</b> <span style='color:#6b7280;font-size:12px;'>({_day_city} 도착 후 점심 전·후 짐 보관 → 오후 일정 시작)</span></div></div>", unsafe_allow_html=True)
                if d_hotel is not None:
                    gmap_pts.append(urllib.parse.quote(f"{h_display} {_day_city}"))
            elif nights > 0 and not (d == 0 and is_flight):
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{h_display}</b> <span style='color:#6b7280;font-size:12px;'>({_day_city} 출발 숙소 · {slots[0]})</span></div></div>", unsafe_allow_html=True)
                if d_hotel is not None:
                    gmap_pts.append(urllib.parse.quote(f"{h_display} {_day_city}"))

            _checkin_shown = False
            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                move_txt = f"숙소에서 {lmode} 약 {lm}분" if (i == 0 and d_hotel is not None) else (f"이전 장소에서 {lmode} 약 {lm}분" if i > 0 else "첫 일정 출발")
                _day_dot_col = DAY_COLORS[d % len(DAY_COLORS)]
                _is_cust_row = bool(row.get("is_custom", False))
                _star_mark = "<span style='color:#f59e0b;font-weight:700;'>★ </span>" if _is_cust_row else ""
                _dot_bg = "#c2185b" if _is_cust_row else _day_dot_col
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:{_dot_bg};'>{i+1}</div><div>{_star_mark}<b>{row['name']}</b> <span style='color:#6b7280;font-size:12px;'>· {row['slot_name']} · {move_txt}</span></div></div>", unsafe_allow_html=True)
                gmap_pts.append(urllib.parse.quote(f"{row['name']} {_day_city}"))
                if _is_move_day and not _checkin_shown and ("오후" in str(row["slot_name"]) or i == max(0, len(chunk) // 2)):
                    st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>체</div><div><b>{h_display} 체크인 (15:00 이후)</b> <span style='color:#6b7280;font-size:12px;'>(객실 입실 · 짐 정리 후 저녁 일정 이동)</span></div></div>", unsafe_allow_html=True)
                    _checkin_shown = True

            if nights > 0:
                end_move = ""
                if d_hotel is not None and len(ds["legs"]) > len(chunk):
                    lm_e, lmode_e, _ = ds["legs"][-1]
                    end_move = f" · {lmode_e} 약 {lm_e}분"
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{h_display} 복귀</b> <span style='color:#6b7280;font-size:12px;'>({_day_city} 숙소{end_move})</span></div></div>", unsafe_allow_html=True)
                if d_hotel is not None:
                    gmap_pts.append(urllib.parse.quote(f"{h_display} {_day_city}"))

            st.caption(f"{transport_mode} 기준 약 **{ds['dist']:.1f}km · {ds['min']}분** (2-opt 최단동선 최적화 적용)")
            if gmap_pts:
                st.link_button("구글 지도로 길찾기 ↗", "https://www.google.com/maps/dir/" + "/".join(gmap_pts), use_container_width=True)

            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                sc = row["simple_cat"]
                cat_cls = "badge-cat-food" if sc == "맛집" else ("badge-cat-cafe" if sc == "카페" else "badge-cat-tour")
                move_badge = f"<span class='badge badge-move'>{lmode} {lm}분</span>" if i > 0 else ""
                custom_badge = f"<span class='badge badge-cat-custom'>🎯 {row.get('custom_kw', '필수')}</span>" if row.get("is_custom", False) else ""
                subcat_badge = f"<span class='badge badge-cat-food'>{row['food_subcat']}</span>" if row.get("food_subcat") and row["food_subcat"] != "기타 음식" else ""
                desc_text = make_rich_description(row, _day_city)
                _badge_bg = "#c2185b" if row.get("is_custom", False) else DAY_COLORS[d % len(DAY_COLORS)]
                _star_card = "<span style='color:#f59e0b;font-weight:700;'>★ </span>" if row.get("is_custom", False) else ""
                card_html = (
                    f"<div class='place-card'>"
                    f"<div><span class='badge-num' style='background:{_badge_bg};'>{i+1}</span>{_star_card}<b>{row['name']}</b> &nbsp;<span style='color:#d97706;'>⭐ {row['rating']} ({int(row['review_count']):,})</span></div>"
                    f"<div style='margin-top:6px;'>"
                    f"{custom_badge}<span class='badge {cat_cls}'>{sc}</span>{subcat_badge}"
                    f"<span class='badge badge-slot'>{row['slot_name']}</span>{move_badge}"
                    f"<span class='badge badge-cost'>1인 약 {int(row['cost']):,}원</span>"
                    f"</div>"
                    f"<div class='place-desc'>{desc_text}</div>"
                    f"</div>"
                )
                st.markdown(card_html, unsafe_allow_html=True)

                bc1, bc2 = st.columns(2)
                q_place = urllib.parse.quote(f"{row['name']} {_day_city}")
                with bc1:
                    st.link_button("구글맵에서 보기 ↗", f"https://www.google.com/maps/search/?api=1&query={q_place}", use_container_width=True)
                with bc2:
                    st.link_button("구글 검색 ↗", f"https://www.google.com/search?q={q_place}", use_container_width=True)

    st.divider()
    st.subheader("📄 동선 일정표 PDF 저장")
    # 한글 깨짐 없이 어떤 브라우저에서도 깔끔하게 PDF로 저장할 수 있는 인쇄용 HTML 생성
    _pdf_days_html = []
    for _pd_i in range(days):
        if _pd_i >= len(active_buckets) or active_buckets[_pd_i].empty:
            continue
        _p_chunk = active_buckets[_pd_i]
        _p_date = start_date + datetime.timedelta(days=_pd_i)
        _p_wd = ["월", "화", "수", "목", "금", "토", "일"][_p_date.weekday()]
        _p_city = day_cities_map[_pd_i] if _pd_i < len(day_cities_map) else city
        _p_hotel = selected_hotel_by_city.get(_p_city)
        _p_h_name = _p_hotel["name"] if _p_hotel is not None else hotel_tier
        _p_mv = (_pd_i > 0 and _pd_i < len(day_cities_map) and day_cities_map[_pd_i] != day_cities_map[_pd_i - 1])
        _p_mv_tag = f" [이동: {day_cities_map[_pd_i-1]} → {_p_city}]" if _p_mv else ""
        _rows_html = []
        for _pi, (_, _pr) in enumerate(_p_chunk.iterrows(), 1):
            _rows_html.append(
                f"<tr>"
                f"<td style='padding:6px 8px;border:1px solid #ddd;text-align:center;'>{_pi}</td>"
                f"<td style='padding:6px 8px;border:1px solid #ddd;'><b>{_pr['name']}</b></td>"
                f"<td style='padding:6px 8px;border:1px solid #ddd;text-align:center;'>{_pr['simple_cat']}</td>"
                f"<td style='padding:6px 8px;border:1px solid #ddd;text-align:center;'>{_pr['slot_name']}</td>"
                f"<td style='padding:6px 8px;border:1px solid #ddd;text-align:right;'>약 {int(_pr['cost']):,}원</td>"
                f"</tr>"
            )
        _pdf_days_html.append(
            f"<div style='margin-bottom:20px;page-break-inside:avoid;'>"
            f"<h3 style='margin:0 0 6px 0;color:#4c1d95;'>{_pd_i+1}일차 · {_p_date.month}/{_p_date.day}({_p_wd}) {_p_city}{_p_mv_tag}</h3>"
            f"<div style='font-size:12px;color:#555;margin-bottom:6px;'>숙소: {_p_h_name}</div>"
            f"<table style='width:100%;border-collapse:collapse;font-size:12.5px;'>"
            f"<thead><tr style='background:#f3f4f6;'>"
            f"<th style='padding:6px;border:1px solid #ddd;width:40px;'>순서</th>"
            f"<th style='padding:6px;border:1px solid #ddd;'>장소</th>"
            f"<th style='padding:6px;border:1px solid #ddd;width:70px;'>분류</th>"
            f"<th style='padding:6px;border:1px solid #ddd;width:130px;'>시간대</th>"
            f"<th style='padding:6px;border:1px solid #ddd;width:95px;'>1인 예상</th>"
            f"</tr></thead><tbody>{''.join(_rows_html)}</tbody></table></div>"
        )

    _pdf_html_doc = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>{route_summary} 여행 일정표</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif; color: #111827; padding: 20px; line-height: 1.5; }}
h1 {{ font-size: 20px; margin-bottom: 4px; }}
.meta {{ font-size: 13px; color: #4b5563; margin-bottom: 16px; border-bottom: 2px solid #6b4ce6; padding-bottom: 10px; }}
.no-print {{ margin-bottom: 14px; }}
@media print {{ .no-print {{ display: none; }} body {{ padding: 0; }} }}
</style>
</head>
<body>
<div class="no-print">
  <button onclick="window.print()" style="background:#6b4ce6;color:#fff;border:none;padding:10px 18px;border-radius:8px;font-weight:700;cursor:pointer;">🖨️ 지금 PDF로 저장 / 인쇄</button>
</div>
<h1>✈️ {route_summary} 여행 일정표</h1>
<div class="meta">
  일정: {schedule_label} ({start_date} ~ {end_date}) | 인원: {group_type} {int(num_people)}명 | 선택안: {plan_choice}<br>
  예상 현지 예산: 약 {local_total:,}원 (인당 약 {_pp_total:,}원) · 숙박/항공/고속철도/기념품 비용 제외
</div>
{''.join(_pdf_days_html)}
</body>
</html>"""

    st.download_button(
        label="📥 동선 일정표 다운로드 (브라우저에서 열기 → PDF로 저장)",
        data=_pdf_html_doc.encode("utf-8"),
        file_name=f"travel_plan_{start_date}.html",
        mime="text/html",
        use_container_width=True,
    )
    st.caption("※ 내려받은 파일을 열어 상단의 **'지금 PDF로 저장 / 인쇄'** 버튼을 누르시면 한글 깨짐 없이 깔끔한 PDF로 저장됩니다.")

    st.divider()
    st.link_button("🧳 여행 필수 준비물 특가 보러가기 (쿠팡)", PARTNER_IDS["coupang_link"], use_container_width=True)
    st.caption("※ 본 페이지에는 제휴 마케팅 링크가 포함되어 있으며, 구매·예약 시 일정 수수료를 제공받을 수 있습니다.")
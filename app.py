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

# 대표 메뉴 안내 사전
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
    """대표 메뉴·판매 품목·특징·방문 팁을 담은 3~4줄 상세 설명 생성"""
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
            lines.append(f"사용자님이 직접 추가하신 **'{row.get('custom_kw', '필수 테마')}' 필수 방문지**로, 최우선으로 동선에 반영되었습니다.")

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

def build_day_with_strict_slots(pool_df, visit_slots, used_names, used_food_subcats, allow_repeat_keywords, optimize_mode="distance", max_day_budget_pp=None):
    """
    - 점심/저녁 슬롯에는 반드시 맛집(또는 상점가/시장) 우선 배정
    - 동일 음식 서브카테고리(예: 규카츠 먹었으면 다른 날 규카츠 제외) 자동 중복 차단
    - 단, 사용자가 허용한 테마 키워드(예: 라멘 투어)는 중복 허용
    """
    avail = pool_df[~pool_df["name"].isin(used_names)].copy()
    if avail.empty:
        return pd.DataFrame()

    picked_rows = []
    local_used = set()
    local_food_subcats = set()

    def is_food_allowed(subcat_val, name_val):
        # 사용자가 허용한 키워드(예: 라멘)는 중복 허용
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
            if within.empty:
                return None
            c = within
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

    # 사용자가 직접 검색해 추가한 필수 장소가 있으면 최우선 1개 포함
    custom_avail = avail[avail.get("is_custom", False) == True] if "is_custom" in avail.columns else pd.DataFrame()
    anchor = None

    slot_list = list(visit_slots)
    if not custom_avail.empty and len(slot_list) > 0:
        cr = pick_one(custom_avail, anchor, check_food_dup=False, allow_over_budget=True)
        if cr is not None:
            picked_rows.append(cr)
            anchor = (cr["lat"], cr["lon"])
            slot_list = slot_list[1:]

    for slot in slot_list:
        if slot in ["점심", "저녁"]:
            r = pick_one(food_pool, anchor, check_food_dup=True)
            if r is None:
                r = pick_one(food_or_market, anchor, check_food_dup=True)
            if r is None:
                r = pick_one(avail, anchor, check_food_dup=True)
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

def build_plan_trip(city_df, days, visit_slots, mode_key, allow_repeat_keywords, max_day_budget_pp=None):
    used = set()
    used_food_subcats = set()
    buckets = []
    base_df = city_df.copy()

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

def build_hotel_links(city, check_in, check_out, guests, rooms, tier_name):
    tier = HOTEL_TIERS[tier_name]
    q_city = urllib.parse.quote(f"{city} {tier['query']}")
    q_plain = urllib.parse.quote(city)
    ci, co = check_in.strftime("%Y-%m-%d"), check_out.strftime("%Y-%m-%d")
    return [
        {"name": f"[아고다] {city} {tier_name} 검색", "desc": f"{ci} ~ {co} · {guests}명 / 객실 {rooms}개 기준", "url": f"https://www.agoda.com/ko-kr/search?city={q_plain}&checkIn={ci}&checkOut={co}&adults={guests}&rooms={rooms}&cid={PARTNER_IDS['agoda_cid']}"},
        {"name": f"[트립닷컴] {city} {tier['query']} 비교", "desc": f"평점·후기순 정렬 · {tier_name} 예산대 필터", "url": f"https://kr.trip.com/hotels/list?keyword={q_city}&checkin={ci}&checkout={co}&adult={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}"},
        {"name": f"[구글 호텔] {city} 위치·시세 확인", "desc": "지도 위치와 실제 1박 시세 빠르게 비교", "url": f"https://www.google.com/travel/hotels/{q_plain}?q={q_city}"},
    ]

def build_flight_links(origin, dest, dep_date, ret_date, guests, cabin_class):
    cabin_en = "Business" if "비즈니스" in cabin_class else "Economy"
    trip_cabin = "b" if "비즈니스" in cabin_class else "y"
    d1, d2 = dep_date.strftime("%Y-%m-%d"), ret_date.strftime("%Y-%m-%d")
    q_route = urllib.parse.quote(f"{origin} {dest} 항공권 {cabin_class}")
    return [
        {"name": f"[트립닷컴] {origin} → {dest} ({cabin_class}) 왕복 항공편", "desc": f"{d1} 출발 ~ {d2} 귀국 · {guests}명 기준 실시간 특가", "url": f"https://kr.trip.com/flights/?dcity={urllib.parse.quote(origin)}&acity={urllib.parse.quote(dest)}&ddate={d1}&rdate={d2}&triptype=rt&class={trip_cabin}&quantity={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}"},
        {"name": f"[아고다] {origin} → {dest} ({cabin_class}) 항공 검색", "desc": "숙소+항공 함께 비교하고 파트너스 혜택 적용", "url": f"https://www.agoda.com/ko-kr/flights?cid={PARTNER_IDS['agoda_cid']}"},
        {"name": f"[구글 플라이트] {origin} → {dest} {cabin_en} 최저가 달력", "desc": "날짜별 가격 변동 추이 한눈에 보기", "url": f"https://www.google.com/travel/flights?q={q_route}"},
    ]

# ==========================================
# 3. Google Places API (API 키 방식) 수집
# ==========================================
def get_api_key():
    if "GOOGLE_PLACES_API_KEY" in st.secrets:
        return st.secrets["GOOGLE_PLACES_API_KEY"]
    return os.environ.get("GOOGLE_PLACES_API_KEY", "")

def fetch_custom_keyword_places(city_name, keyword):
    """사용자 테마/필수 키워드(예: 치이카와, 라멘) 실시간 검색 후 반환"""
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
        cost = cost_map.get(p.get("priceLevel", ""), 15000)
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
    """동선 중심 인근에서 선택한 숙소 등급에 맞는 추천 호텔 5곳 조회"""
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
        res = requests.post(url, headers=headers, json={"textQuery": q, "languageCode": "ko", "maxResultCount": 12}, timeout=15)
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
            cost = cost_map.get(p.get("priceLevel", ""), 12000 if "카페" in cat else 20000)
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
if "custom_places" not in st.session_state:
    st.session_state.custom_places = []
if "souvenir_place" not in st.session_state:
    st.session_state.souvenir_place = None
if "souvenir_target_day" not in st.session_state:
    st.session_state.souvenir_target_day = None
if "custom_target_day" not in st.session_state:
    st.session_state.custom_target_day = None
if "custom_target_time" not in st.session_state:
    st.session_state.custom_target_time = "상관없음 (자동)"
if "excluded_places" not in st.session_state:
    st.session_state.excluded_places = {}
if "edit_course_mode" not in st.session_state:
    st.session_state.edit_course_mode = False

st.title("✈️ AI 여행 동선 & 예산 플래너")
st.caption("최단거리 2-opt 최적화 **1안/2안/3안 비교 지도** · **동일 메뉴 중복 제거** · **필수 테마(치이카와·라멘 투어 등) 검색 반영**")

df_all = load_data()
saved_cities = sorted(df_all["city"].dropna().unique().tolist()) if not df_all.empty else []

with st.container(border=True):
    st.subheader("1️⃣ 출발지 · 목적지 & 일정")
    r1c1, r1c2, r1c3 = st.columns([1, 1, 1])
    with r1c1:
        origin_city = st.text_input("🛫 출발지", value="서울").strip()
    with r1c2:
        dest_city = st.text_input("🛬 목적지 (여행 도시)", value=saved_cities[0] if saved_cities else "오사카").strip()
    with r1c3:
        schedule_type = st.selectbox("🗓️ 일정", ["당일치기 (0박 1일)", "1박 2일", "2박 3일", "3박 4일"], index=2)

    if saved_cities:
        st.caption(f"💾 저장된 도시: {', '.join(saved_cities)}")

    d1c1, d1c2 = st.columns(2)
    nights_map = {"당일치기 (0박 1일)": 0, "1박 2일": 1, "2박 3일": 2, "3박 4일": 3}
    nights = nights_map[schedule_type]
    days = nights + 1
    with d1c1:
        start_date = st.date_input("📅 출발일", value=datetime.date.today() + datetime.timedelta(days=14))
    end_date = start_date + datetime.timedelta(days=nights)
    with d1c2:
        st.text_input("📅 도착/체크아웃일", value=end_date.strftime("%Y-%m-%d"), disabled=True)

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
    with i1:
        intensity = st.selectbox("⏱️ 하루 일정 강도", ["기본", "부지런", "여유"])
    with i2:
        transport_mode = st.selectbox("🚗 이동수단 (30분 이하는 도보)", TRANSPORT_OPTIONS)

    h1, h2, h3 = st.columns(3)
    with h1:
        hotel_tier = st.selectbox("🏨 숙소 등급", list(HOTEL_TIERS.keys()))
    with h2:
        hotel_move = st.selectbox("🔄 숙소 이동 옵션", ["고정 숙소 (연박)", "일차별 숙소 이동 (동선 최적화)"])
    with h3:
        total_budget_input = st.number_input(
            "💰 총 예산 (원 · 전체 일정, 숙박/항공/기념품 제외)",
            min_value=50000,
            max_value=50000000,
            value=300000,
            step=50000,
            help="전체 일정·전체 인원 기준(식비·카페·입장료·교통비) 총 예산입니다. 숙박·항공·기념품 비용은 제외됩니다.",
        )

    st.divider()
    st.subheader("3️⃣ 필수 테마 · 취향 옵션 (동선 반영)")
    t1, t2, t3, t4 = st.columns([1.8, 1, 1, 1.1])
    with t1:
        custom_kw_input = st.text_input(
            "🎯 꼭 가고 싶은 키워드 (쉼표로 구분, 예: 치이카와, 라멘)",
            value="",
            placeholder="예: 치이카와, 라멘",
        )
    with t2:
        custom_day_options = ["자동 배치"] + [f"{d+1}일차" for d in range(days)]
        custom_day_choice = st.selectbox(
            "📅 키워드 방문 날짜",
            custom_day_options,
            help="특정 날짜에 꼭 가고 싶다면 일차를 선택하세요.",
        )
    with t3:
        custom_time_options = ["상관없음 (자동)", "아침", "점심", "저녁", "야간"]
        custom_time_choice = st.selectbox(
            "⏰ 방문 시간대",
            custom_time_options,
            help="아침/점심/저녁/야간 중 원하는 시간대를 고르면 동선 순서에 반영됩니다.",
        )
    with t4:
        allow_repeat_input = st.text_input(
            "🍜 중복 허용 음식 (예: 라멘)",
            value="",
            placeholder="예: 라멘, 초밥",
        )
    st.caption("※ 기본 설정에서는 **규카츠·오니기리 등 동일 메뉴가 여러 날 겹치지 않게 자동 제외**되며, 위에 적은 음식만 중복 허용됩니다.")

    st.divider()
    st.subheader("4️⃣ 기념품샵 방문 옵션 (동선 반영)")
    s1, s2, s3 = st.columns([1, 1, 2])
    with s1:
        visit_souvenir = st.checkbox("🛍️ 기념품샵 들르기", value=False)
    with s2:
        souvenir_day_options = ["마지막 날 (추천)"] + [f"{d+1}일차" for d in range(days)]
        souvenir_day_choice = st.selectbox(
            "📅 방문 날짜",
            souvenir_day_options,
            disabled=not visit_souvenir,
        )
    with s3:
        souvenir_name_input = st.text_input(
            "🏪 원하는 기념품샵 이름 (비워두면 인기 기념품샵 자동 추천)",
            value="",
            placeholder="예: 돈키호테 도톤보리, 로프트, 칼디, 무인양품",
            disabled=not visit_souvenir,
        )

    if st.button("🚀 맞춤 1안/2안/3안 동선 & 예산 분석", type="primary", use_container_width=True):
        if not dest_city:
            st.warning("목적지 도시 이름을 입력해 주세요.")
        else:
            if dest_city not in saved_cities:
                with st.spinner(f"📡 '{dest_city}'의 구글 평점·리뷰·식당 데이터를 실시간 수집 중입니다..."):
                    try:
                        added = fetch_and_save_city(dest_city)
                        st.success(f"'{dest_city}' 장소 {added}개를 새로 수집해 저장했습니다!")
                    except Exception as e:
                        st.error(f"데이터 수집 중 오류가 발생했습니다: {e}")
                        st.stop()

            # 사용자 필수 키워드 실시간 검색 추가
            custom_found = []
            kw_list = [k.strip() for k in custom_kw_input.split(",") if k.strip()]
            if kw_list:
                with st.spinner(f"🔎 필수 키워드({', '.join(kw_list)}) 장소를 검색해 동선에 반영 중입니다..."):
                    for kw in kw_list:
                        custom_found.extend(fetch_custom_keyword_places(dest_city, kw))
            # 기념품샵 검색 추가
            souvenir_place = None
            souvenir_target_day = None
            if visit_souvenir:
                sq = souvenir_name_input.strip() if souvenir_name_input.strip() else "기념품샵"
                with st.spinner(f"🛍️ '{dest_city} {sq}' 기념품샵 위치를 검색해 동선에 반영 중입니다..."):
                    s_results = fetch_custom_keyword_places(dest_city, sq)
                    if s_results:
                        souvenir_place = s_results[0]
                        souvenir_place["is_souvenir"] = True
                        souvenir_place["custom_kw"] = "기념품샵"
                        if souvenir_day_choice == "마지막 날 (추천)":
                            souvenir_target_day = days - 1
                        else:
                            souvenir_target_day = max(0, min(days - 1, int(souvenir_day_choice.replace("일차", "")) - 1))

            st.session_state.souvenir_place = souvenir_place
            st.session_state.souvenir_target_day = souvenir_target_day
            if custom_day_choice == "자동 배치":
                st.session_state.custom_target_day = None
            else:
                st.session_state.custom_target_day = max(0, min(days - 1, int(custom_day_choice.replace("일차", "")) - 1))
            st.session_state.custom_target_time = custom_time_choice
            st.session_state.custom_places = custom_found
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

    # 사용자 검색 필수 장소 병합
    if st.session_state.custom_places:
        cdf = pd.DataFrame(st.session_state.custom_places)
        cdf = cdf[cdf["city"] == city]
        if not cdf.empty:
            city_df["is_custom"] = False
            city_df["custom_kw"] = ""
            city_df = pd.concat([cdf, city_df], ignore_index=True).drop_duplicates(subset=["name"], keep="first")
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
        if row.get("is_custom", False):
            return -10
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

    # 입력받은 총 예산(전체 일정·전체 인원)을 일수(days)로 나누어 일일 예산과 정확히 일치시킴
    total_budget = int(total_budget_input)
    daily_budget = int(round(total_budget / max(1, days)))
    max_day_budget_pp = int(daily_budget // max(1, int(num_people)))

    excl_list = st.session_state.excluded_places.get(city, [])
    filtered_city_df = city_df[~city_df["name"].isin(excl_list)].copy() if excl_list else city_df.copy()
    if filtered_city_df.empty:
        filtered_city_df = city_df.copy()

    all_plans = {}
    for pk in PLAN_STYLES.keys():
        all_plans[pk] = build_plan_trip(filtered_city_df, days, visit_slots, pk, allow_repeat_kws, max_day_budget_pp=max_day_budget_pp)

    # 필수 키워드(예: 치이카와 등)가 1안·2안·3안 모두에 최소 1곳씩 반드시 포함되도록 보장
    if st.session_state.get("custom_places"):
        c_df_all = pd.DataFrame(st.session_state.custom_places)
        c_df_all = c_df_all[c_df_all["city"] == city]
        if not c_df_all.empty and "custom_kw" in c_df_all.columns:
            seen_kws = c_df_all["custom_kw"].dropna().unique().tolist()
            for kw in seen_kws:
                kw_best = c_df_all[c_df_all["custom_kw"] == kw].sort_values(by="score", ascending=False).iloc[0].to_dict()
                kw_best["simple_cat"] = classify_simple_cat(kw_best.get("cat", ""), kw_best.get("query_tag", ""), kw_best.get("name", ""))
                kw_best["food_subcat"] = detect_food_subcategory(kw_best.get("name", ""), kw_best.get("cat", "")) if kw_best["simple_cat"] == "맛집" else ""
                c_time = st.session_state.get("custom_target_time", "상관없음 (자동)")
                time_label = f" · {c_time}" if c_time != "상관없음 (자동)" else ""
                kw_best["slot_name"] = f"필수 ({kw}{time_label})"
                kw_best["is_custom"] = True
                kw_best["custom_kw"] = kw
                kw_best_df = pd.DataFrame([kw_best])
                for pk in all_plans.keys():
                    # 이미 다른 날짜에 들어가 있더라도 사용자가 특정 날짜/시간대를 지정했으면 제거 후 재삽입
                    c_td = st.session_state.get("custom_target_day")
                    for d_idx in range(len(all_plans[pk])):
                        ch = all_plans[pk][d_idx]
                        if not ch.empty and kw_best["name"] in ch["name"].values:
                            if (c_td is not None and d_idx != c_td) or c_time != "상관없음 (자동)":
                                all_plans[pk][d_idx] = ch[ch["name"] != kw_best["name"]].reset_index(drop=True)
                    already_in = any(
                        (not ch.empty) and (kw_best["name"] in ch["name"].values)
                        for ch in all_plans[pk]
                    )
                    if not already_in:
                        target_d = c_td if (c_td is not None and 0 <= c_td < days) else 0
                        cur_chunk = all_plans[pk][target_d]
                        if cur_chunk.empty:
                            all_plans[pk][target_d] = kw_best_df.copy()
                        else:
                            if c_time == "아침":
                                all_plans[pk][target_d] = pd.concat([kw_best_df, cur_chunk], ignore_index=True)
                            elif c_time == "점심":
                                mid = max(1, len(cur_chunk) // 3)
                                all_plans[pk][target_d] = pd.concat([cur_chunk.iloc[:mid], kw_best_df, cur_chunk.iloc[mid:]], ignore_index=True)
                            elif c_time == "저녁":
                                mid = max(1, (len(cur_chunk) * 2) // 3)
                                all_plans[pk][target_d] = pd.concat([cur_chunk.iloc[:mid], kw_best_df, cur_chunk.iloc[mid:]], ignore_index=True)
                            elif c_time == "야간":
                                all_plans[pk][target_d] = pd.concat([cur_chunk, kw_best_df], ignore_index=True)
                            else:
                                merged = pd.concat([cur_chunk, kw_best_df], ignore_index=True)
                                all_plans[pk][target_d] = optimize_tsp_2opt(merged)

    # 선택한 날짜에 기념품샵 강제 삽입 후 2-opt 최단동선 재정렬
    sv_place = st.session_state.get("souvenir_place")
    sv_day = st.session_state.get("souvenir_target_day")
    if sv_place is not None and sv_day is not None and sv_place.get("city") == city and 0 <= sv_day < days:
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
                # 기념품샵 슬롯명 유지
                merged["slot_name"] = [
                    "기념품 쇼핑" if r["name"] == sv_place["name"] else r["slot_name"]
                    for _, r in merged.iterrows()
                ]
                all_plans[pk][sv_day] = merged

    st.markdown("---")
    st.subheader(f"📊 {city} 최적화 루트 비교 ({group_type} {int(num_people)}명 · {intensity} · {hotel_move})")

    if "plan_choice" not in st.session_state or st.session_state.plan_choice not in PLAN_STYLES:
        st.session_state.plan_choice = list(PLAN_STYLES.keys())[0]
    plan_choice = st.session_state.plan_choice

    day_view = st.radio("📅 일차 필터 (예산 · 이동거리 · 이동시간 연동)", ["전체 일차 보기"] + [f"{d+1}일차 보기" for d in range(days)], horizontal=True)
    visible_days = list(range(days)) if day_view == "전체 일차 보기" else [int(day_view.replace("일차 보기", "")) - 1]
    active_buckets = all_plans[plan_choice]

    # 추천 호텔 5곳 조회 (동선 시작/끝 기준)
    _non_empty = [c for c in active_buckets if not c.empty]
    _center_lat = float(pd.concat(_non_empty, ignore_index=True)["lat"].mean()) if _non_empty else float(city_df["lat"].mean())
    _center_lon = float(pd.concat(_non_empty, ignore_index=True)["lon"].mean()) if _non_empty else float(city_df["lon"].mean())
    rec_hotels = fetch_recommended_hotels(city, hotel_tier, _center_lat, _center_lon, max_count=5) if nights > 0 else []

    hotel_state_key = f"sel_hotel_{city}_{hotel_tier}"
    if hotel_state_key not in st.session_state or st.session_state[hotel_state_key] >= len(rec_hotels):
        st.session_state[hotel_state_key] = 0
    selected_hotel = rec_hotels[st.session_state[hotel_state_key]] if rec_hotels else None

    day_summaries = []
    total_dist_km, total_move_min, move_cost_per_person, food_act_per_person = 0.0, 0, 0, 0
    for d, chunk in enumerate(active_buckets):
        d_dist, d_min, d_cost, d_food_pp, legs = 0.0, 0, 0, 0, []
        if not chunk.empty:
            _non_sv = chunk[chunk.get("custom_kw", "") != "기념품샵"] if "custom_kw" in chunk.columns else chunk
            d_food_pp = int(_non_sv["cost"].sum()) if not _non_sv.empty else 0
            food_act_per_person += d_food_pp
            for i in range(len(chunk)):
                if i == 0:
                    if selected_hotel is not None:
                        dk_h = haversine_km(selected_hotel["lat"], selected_hotel["lon"], chunk.iloc[0]["lat"], chunk.iloc[0]["lon"])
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
            if selected_hotel is not None:
                dk_end = haversine_km(chunk.iloc[-1]["lat"], chunk.iloc[-1]["lon"], selected_hotel["lat"], selected_hotel["lon"])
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
    hotel_per_night = HOTEL_TIERS[hotel_tier]["avg"]
    total_hotel_cost = nights * rooms_needed * hotel_per_night
    est_flight_pp = (120000 if "제주" in dest_city else 380000) * (3 if "비즈니스" in cabin_class else 1) if is_flight else 0
    total_flight_cost = est_flight_pp * int(num_people)
    total_food_act = food_act_per_person * int(num_people)
    total_move_cost = (move_cost_per_person * int(num_people)) if transport_mode != "자차/렌트" else move_cost_per_person
    local_total = total_food_act + total_move_cost  # 숙박·항공·기념품 제외 현지 총경비
    local_per_person = int(round(local_total / max(1, int(num_people))))
    grand_total = local_total + total_hotel_cost + total_flight_cost

    # 선택된 일차(전체 또는 N일차)에 맞춘 예산 · 이동거리 · 이동시간 표시
    m1, m2, m3, m4 = st.columns(4)
    if day_view == "전체 일차 보기":
        m1.metric("총 예산 (숙박·항공·기념품 제외)", f"{int(total_budget):,}원")
        m2.metric(f"현지 합산 ({int(num_people)}명 · 숙박/항공/기념품 제외)", f"{local_total:,}원")
        m3.metric("총 이동거리", f"{total_dist_km:.1f}km")
        m4.metric("총 이동시간", f"{total_move_min}분")
    else:
        sel_d = visible_days[0]
        ds_sel = day_summaries[sel_d]
        m1.metric(f"{sel_d+1}일차 목표 예산", f"{int(daily_budget):,}원", delta="숙박·항공·기념품 제외")
        m2.metric(f"{sel_d+1}일차 현지 합산 ({int(num_people)}명)", f"{ds_sel['local_total']:,}원", delta=f"일일 예산 대비 {int(daily_budget) - ds_sel['local_total']:+,}원")
        m3.metric(f"{sel_d+1}일차 이동거리", f"{ds_sel['dist']:.1f}km")
        m4.metric(f"{sel_d+1}일차 이동시간", f"{ds_sel['min']}분")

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
            with st.popover("🏨 호텔 변경 (5곳)", use_container_width=True):
                st.caption("클릭하면 지도 동선과 예약 링크가 즉시 바뀝니다.")
                for h_i, h_item in enumerate(rec_hotels):
                    is_cur = (h_i == st.session_state[hotel_state_key])
                    h_label = f"{'✅ ' if is_cur else ''}{h_i+1}. {h_item['name']} (⭐{h_item['rating']})"
                    if st.button(h_label, key=f"chg_hotel_btn_{h_i}", type="primary" if is_cur else "secondary", use_container_width=True):
                        st.session_state[hotel_state_key] = h_i
                        st.rerun()

    sample_df = pd.concat([c for c in active_buckets if not c.empty], ignore_index=True)
    m = folium.Map(location=[sample_df["lat"].mean(), sample_df["lon"].mean()], zoom_start=12, tiles="https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}", attr="Google Maps")

    for pk, buckets in all_plans.items():
        if pk == plan_choice:
            continue
        col = PLAN_STYLES[pk]["color"]
        for d in visible_days:
            if d < len(buckets) and not buckets[d].empty:
                folium.PolyLine(list(zip(buckets[d]["lat"], buckets[d]["lon"])), color=col, weight=2.5, opacity=0.28, dash_array="6, 8", tooltip=f"{pk} · Day {d+1}").add_to(m)

    # 날짜별 색상 범례 (안 내부에서 1일차·2일차·3일차 색깔 구분)
    day_legend_parts = [
        f"<span style='margin-right:10px;'><b style='color:{DAY_COLORS[d % len(DAY_COLORS)]};'>━━</b> {d+1}일차</span>"
        for d in visible_days
    ]
    if st.session_state.get("custom_places"):
        day_legend_parts.append("<span><b style='color:#f59e0b;'>★</b> 필수 키워드</span>")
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
        if selected_hotel is not None:
            h_coord = (selected_hotel["lat"], selected_hotel["lon"])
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

    if selected_hotel is not None:
        h_icon_html = '<div style="background:#0284c7;color:white;border-radius:50%;width:30px;height:30px;text-align:center;line-height:28px;font-size:13px;font-weight:700;border:2px solid white;box-shadow:0 2px 6px rgba(0,0,0,.4);">숙</div>'
        h_popup = f"<b>🏨 숙소(출발/도착): {selected_hotel['name']}</b><br>⭐ {selected_hotel['rating']} (리뷰 {selected_hotel['review_count']:,})"
        folium.Marker(location=[selected_hotel["lat"], selected_hotel["lon"]], popup=h_popup, icon=folium.DivIcon(html=h_icon_html)).add_to(m)

    st_folium(m, width=700, height=400, use_container_width=True, returned_objects=[])

    with st.expander(f"💰 현지 예산 합계 상세 (숙박·항공·기념품 제외 총액: {local_total:,}원)", expanded=False):
        cost_rows = [
            {"항목": "식비 · 카페 · 입장료", "1인 기준": f"{food_act_per_person:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_food_act:,}원"},
            {"항목": "현지 교통", "1인 기준": f"{move_cost_per_person:,}원", "수량": "차량 1대" if transport_mode == "자차/렌트" else f"{int(num_people)}명", "합계": f"{total_move_cost:,}원"},
        ]
        st.dataframe(pd.DataFrame(cost_rows), use_container_width=True, hide_index=True)
        st.caption("※ 숙박비, 항공권, 기념품 구매 비용은 위 현지 예산 합계에서 제외되어 있습니다. 아래 검색 링크에서 별도로 확인해 주세요.")

    if is_flight:
        with st.container(border=True):
            st.markdown(f"**✈️ [{origin_city} → {dest_city}] {cabin_class} 항공편 검색 & 예약 링크**")
            for fl in build_flight_links(origin_city, dest_city, start_date, end_date, int(num_people), cabin_class):
                c_txt, c_btn = st.columns([3, 1])
                with c_txt:
                    st.markdown(f"**{fl['name']}**")
                    st.markdown(f"<span style='color:#6b7280;font-size:13px;'>{fl['desc']}</span>", unsafe_allow_html=True)
                with c_btn:
                    st.link_button("검색/예약 ↗", fl["url"], use_container_width=True)

    if nights > 0 and rec_hotels:
        with st.container(border=True):
            st.markdown(f"**🏨 [{city}] 추천 숙소 TOP {len(rec_hotels)} (선택 시 동선 반영 & 바로 예약)**")
            for h_i, h_item in enumerate(rec_hotels):
                is_cur = (h_i == st.session_state[hotel_state_key])
                hc1, hc2, hc3 = st.columns([3, 1, 1])
                with hc1:
                    badge_cur = " `선택됨`" if is_cur else ""
                    st.markdown(f"**{h_i+1}. {h_item['name']}**{badge_cur} &nbsp; ⭐ {h_item['rating']} ({h_item['review_count']:,})")
                with hc2:
                    if st.button("동선 적용" if not is_cur else "적용 중", key=f"list_hotel_sel_{h_i}", type="primary" if is_cur else "secondary", use_container_width=True, disabled=is_cur):
                        st.session_state[hotel_state_key] = h_i
                        st.rerun()
                with hc3:
                    h_links = build_single_hotel_links(h_item["name"], city, start_date, end_date, int(num_people), rooms_needed)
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

        with st.expander(f"● {d+1}일차 · {cur_date.month}/{cur_date.day} ({weekday_kr}) {city} 코스  ·  {len(chunk)}곳", expanded=True):
            h_display = selected_hotel["name"] if selected_hotel is not None else hotel_tier
            gmap_pts = []
            if nights > 0:
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{h_display}</b> <span style='color:#6b7280;font-size:12px;'>(출발 숙소 · {slots[0]})</span></div></div>", unsafe_allow_html=True)
                if selected_hotel is not None:
                    gmap_pts.append(urllib.parse.quote(f"{h_display} {city}"))

            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                move_txt = f"숙소에서 {lmode} 약 {lm}분" if (i == 0 and selected_hotel is not None) else (f"이전 장소에서 {lmode} 약 {lm}분" if i > 0 else "첫 일정 출발")
                _day_dot_col = DAY_COLORS[d % len(DAY_COLORS)]
                _is_cust_row = bool(row.get("is_custom", False))
                _star_mark = "<span style='color:#f59e0b;font-weight:700;'>★ </span>" if _is_cust_row else ""
                _dot_bg = "#c2185b" if _is_cust_row else _day_dot_col
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:{_dot_bg};'>{i+1}</div><div>{_star_mark}<b>{row['name']}</b> <span style='color:#6b7280;font-size:12px;'>· {row['slot_name']} · {move_txt}</span></div></div>", unsafe_allow_html=True)
                gmap_pts.append(urllib.parse.quote(f"{row['name']} {city}"))

            if nights > 0:
                end_move = ""
                if selected_hotel is not None and len(ds["legs"]) > len(chunk):
                    lm_e, lmode_e, _ = ds["legs"][-1]
                    end_move = f" · {lmode_e} 약 {lm_e}분"
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{h_display} 복귀</b> <span style='color:#6b7280;font-size:12px;'>(오늘 숙소{end_move})</span></div></div>", unsafe_allow_html=True)
                if selected_hotel is not None:
                    gmap_pts.append(urllib.parse.quote(f"{h_display} {city}"))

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
                desc_text = make_rich_description(row, city)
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
                q_place = urllib.parse.quote(f"{row['name']} {city}")
                with bc1:
                    st.link_button("구글맵에서 보기 ↗", f"https://www.google.com/maps/search/?api=1&query={q_place}", use_container_width=True)
                with bc2:
                    st.link_button("구글 검색 ↗", f"https://www.google.com/search?q={q_place}", use_container_width=True)

    st.divider()
    st.link_button("🧳 여행 필수 준비물 특가 보러가기 (쿠팡)", PARTNER_IDS["coupang_link"], use_container_width=True)
    st.caption("※ 본 페이지에는 제휴 마케팅 링크가 포함되어 있으며, 구매·예약 시 일정 수수료를 제공받을 수 있습니다.")
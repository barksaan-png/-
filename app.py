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
        color: #4b5563;
        font-size: 13.5px;
        line-height: 1.5;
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
    "기본": [
        "호텔 조식/휴식",
        "점심",
        "오후 일정",
        "저녁",
        "저녁/심야 일정",
    ],
    "부지런": [
        "호텔 조식",
        "오전 일정",
        "점심",
        "오후 일정",
        "저녁",
        "저녁 일정",
        "심야 일정",
    ],
    "여유": [
        "호텔 휴식",
        "점심",
        "오후 일정",
        "저녁",
        "저녁 간단 일정",
    ],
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

def route_total_distance(df_ordered):
    if len(df_ordered) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(df_ordered)):
        a, b = df_ordered.iloc[i - 1], df_ordered.iloc[i]
        total += haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
    return total

def optimize_tsp_2opt(df_day):
    """Nearest Neighbor + 2-opt으로 하루 이동거리(와리가리) 최소화"""
    n = len(df_day)
    if n <= 2:
        return df_day.reset_index(drop=True)

    pts = df_day.reset_index(drop=True)
    # 1) Nearest Neighbor 초기 경로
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

    # 2) 2-opt 개선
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
        drive_min = max(5, int(round((dist_km * 1.35) / 28.0 * 60.0)))
        return drive_min, "자차/렌트", int(round(dist_km * 250))
    if transport_mode == "택시 위주 대중교통":
        taxi_min = max(5, int(round((dist_km * 1.35) / 26.0 * 60.0)))
        fare = int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
        return taxi_min, "택시", fare
    if dist_km > 12.0:
        taxi_min = max(10, int(round((dist_km * 1.35) / 28.0 * 60.0)))
        fare = int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
        return taxi_min, "택시(장거리)", fare
    transit_min = max(8, int(round((dist_km * 1.3) / 18.0 * 60.0 + 7)))
    return transit_min, "버스/지하철", 1500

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
    if any(k in t for k in ["카페", "커피", "베이커리", "디저트", "로스팅", "스타벅스", "빵"]):
        return "카페"
    if any(k in t for k in ["맛집", "식당", "음식", "레스토랑", "라멘", "스시", "초밥", "야키니쿠", "이자카야", "우동", "소바", "구이", "요리"]):
        return "맛집"
    return "관광지"

def make_place_description(row, city):
    """장소 유형·상점가·식당 여부에 따른 1~2줄 자동 설명 생성"""
    name = str(row["name"])
    cat = str(row["cat"])
    simple = str(row["simple_cat"])
    rating = float(row["rating"])
    reviews = int(row["review_count"])
    summary = str(row.get("summary", "")).strip()

    if summary and summary.lower() != "nan":
        return summary

    if "상점가" in name or "시장" in name or "아케이드" in name or "아메무라" in name:
        return (
            f"{city} 대표 쇼핑·먹거리 상점가로, 길거리 간식(타코야키·꼬치·디저트)부터 "
            f"현지 라멘·덮밥·이자카야까지 한 곳에서 식사를 해결하기 좋습니다. (구글 ⭐ {rating} · 리뷰 {reviews:,}개)"
        )
    if simple == "맛집":
        return (
            f"'{cat}' 카테고리의 검증된 식사 장소입니다. 점심/저녁 메인 식사 슬롯에 배치해 두었으며, "
            f"피크타임에는 웨이팅을 고려해 방문하세요. (구글 ⭐ {rating} · 리뷰 {reviews:,}개)"
        )
    if simple == "카페":
        return (
            f"휴식과 디저트·커피를 즐기기 좋은 {city} 인기 카페입니다. "
            f"이동 중 잠깐 쉬어가거나 오후 일정과 연계하기 좋습니다. (구글 ⭐ {rating} · 리뷰 {reviews:,}개)"
        )
    return (
        f"{city}에서 여행객 만족도가 높은 '{cat}' 명소입니다. "
        f"주변 동선과 묶어 효율적으로 둘러보기에 적합합니다. (구글 ⭐ {rating} · 리뷰 {reviews:,}개)"
    )

def build_day_with_strict_slots(pool_df, visit_slots, used_names, optimize_mode="distance"):
    """
    점심/저녁 슬롯에는 반드시 '맛집'(또는 상점가/시장)이 들어가도록 보장하고,
    나머지 슬롯은 거리 최소화(1안) 또는 평점/밸런스로 채운 뒤 2-opt 최단동선으로 정렬.
    """
    avail = pool_df[~pool_df["name"].isin(used_names)].copy()
    if avail.empty:
        return pd.DataFrame()

    picked_rows = []
    local_used = set()

    def pick_one(candidates, anchor=None):
        c = candidates[~candidates["name"].isin(local_used)]
        if c.empty:
            return None
        if optimize_mode == "distance" and anchor is not None:
            c = c.assign(
                _d=c.apply(lambda r: haversine_km(anchor[0], anchor[1], r["lat"], r["lon"]), axis=1)
            ).sort_values(by=["_d", "score"], ascending=[True, False])
        elif optimize_mode == "top":
            c = c.sort_values(by=["score", "rating"], ascending=[False, False])
        else:  # balance
            if anchor is not None:
                c = c.assign(
                    _d=c.apply(lambda r: haversine_km(anchor[0], anchor[1], r["lat"], r["lon"]), axis=1)
                )
                c = c.assign(_bal=c["score"] - 0.15 * c["_d"]).sort_values(by="_bal", ascending=False)
            else:
                c = c.sort_values(by="score", ascending=False)
        row = c.iloc[0].copy()
        local_used.add(row["name"])
        return row

    food_pool = avail[avail["simple_cat"] == "맛집"]
    food_or_market = avail[
        (avail["simple_cat"] == "맛집")
        | avail["name"].astype(str).str.contains("상점가|시장|야시장", regex=True)
    ]
    tour_pool = avail[avail["simple_cat"] == "관광지"]
    cafe_pool = avail[avail["simple_cat"] == "카페"]

    anchor = None
    for slot in visit_slots:
        if slot in ["점심", "저녁"]:
            r = pick_one(food_pool, anchor)
            if r is None:
                r = pick_one(food_or_market, anchor)
            if r is None:
                r = pick_one(avail, anchor)
        elif "오전" in slot or "오후" in slot:
            r = pick_one(tour_pool, anchor)
            if r is None:
                r = pick_one(cafe_pool, anchor)
            if r is None:
                r = pick_one(avail, anchor)
        else:  # 저녁/심야 일정
            r = pick_one(avail[avail["simple_cat"].isin(["관광지", "맛집", "카페"])], anchor)
            if r is None:
                r = pick_one(avail, anchor)
        if r is not None:
            r["_target_slot"] = slot
            picked_rows.append(r)
            anchor = (r["lat"], r["lon"])

    if not picked_rows:
        return pd.DataFrame()

    day_df = pd.DataFrame(picked_rows).reset_index(drop=True)
    # 2-opt로 이동거리 최소화
    day_df = optimize_tsp_2opt(day_df)
    # 정렬 후 슬롯 이름 부여 (식당은 가능하면 점심/저녁에 매칭)
    day_df["slot_name"] = [visit_slots[i] if i < len(visit_slots) else "자유 일정" for i in range(len(day_df))]
    used_names.update(day_df["name"].tolist())
    return day_df

def build_plan_trip(city_df, days, visit_slots, mode_key):
    """전체 일정을 1안/2안/3안 기준에 따라 생성"""
    used = set()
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
        # 2안은 1안과 차별화되도록 상위 2번째부터 시드 변경 가능
        if mode_key == "2안 (인기·평점 TOP)" and d == 0 and len(base_df) > 4:
            sub = pd.concat([base_df.iloc[1:], base_df.iloc[:1]], ignore_index=True)
        else:
            sub = base_df
        day_df = build_day_with_strict_slots(sub, visit_slots, used, optimize_mode=opt_mode)
        buckets.append(day_df)
    return buckets

def build_hotel_links(city, check_in, check_out, guests, rooms, tier_name):
    tier = HOTEL_TIERS[tier_name]
    q_city = urllib.parse.quote(f"{city} {tier['query']}")
    q_plain = urllib.parse.quote(city)
    ci = check_in.strftime("%Y-%m-%d")
    co = check_out.strftime("%Y-%m-%d")
    return [
        {
            "name": f"[아고다] {city} {tier_name} 검색",
            "desc": f"{ci} ~ {co} · {guests}명 / 객실 {rooms}개 기준",
            "url": f"https://www.agoda.com/ko-kr/search?city={q_plain}&checkIn={ci}&checkOut={co}&adults={guests}&rooms={rooms}&cid={PARTNER_IDS['agoda_cid']}",
        },
        {
            "name": f"[트립닷컴] {city} {tier['query']} 비교",
            "desc": f"평점·후기순 정렬 · {tier_name} 예산대 필터",
            "url": f"https://kr.trip.com/hotels/list?keyword={q_city}&checkin={ci}&checkout={co}&adult={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}",
        },
        {
            "name": f"[구글 호텔] {city} 위치·시세 확인",
            "desc": "지도 위치와 실제 1박 시세 빠르게 비교",
            "url": f"https://www.google.com/travel/hotels/{q_plain}?q={q_city}",
        },
    ]

def build_flight_links(origin, dest, dep_date, ret_date, guests, cabin_class):
    cabin_en = "Business" if "비즈니스" in cabin_class else "Economy"
    trip_cabin = "b" if "비즈니스" in cabin_class else "y"
    d1, d2 = dep_date.strftime("%Y-%m-%d"), ret_date.strftime("%Y-%m-%d")
    q_route = urllib.parse.quote(f"{origin} {dest} 항공권 {cabin_class}")
    return [
        {
            "name": f"[트립닷컴] {origin} → {dest} ({cabin_class}) 왕복 항공편",
            "desc": f"{d1} 출발 ~ {d2} 귀국 · {guests}명 기준 실시간 특가",
            "url": f"https://kr.trip.com/flights/?dcity={urllib.parse.quote(origin)}&acity={urllib.parse.quote(dest)}&ddate={d1}&rdate={d2}&triptype=rt&class={trip_cabin}&quantity={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}",
        },
        {
            "name": f"[아고다] {origin} → {dest} ({cabin_class}) 항공 검색",
            "desc": "숙소+항공 함께 비교하고 파트너스 혜택 적용",
            "url": f"https://www.agoda.com/ko-kr/flights?cid={PARTNER_IDS['agoda_cid']}",
        },
        {
            "name": f"[구글 플라이트] {origin} → {dest} {cabin_en} 최저가 달력",
            "desc": "날짜별 가격 변동 추이 한눈에 보기",
            "url": f"https://www.google.com/travel/flights?q={q_route}",
        },
    ]

# ==========================================
# 3. Google Places API (API 키 방식) 수집
# ==========================================
def get_api_key():
    if "GOOGLE_PLACES_API_KEY" in st.secrets:
        return st.secrets["GOOGLE_PLACES_API_KEY"]
    return os.environ.get("GOOGLE_PLACES_API_KEY", "")

def fetch_and_save_city(city_name):
    api_key = get_api_key()
    if not api_key:
        raise ValueError(
            "Streamlit Secrets에 GOOGLE_PLACES_API_KEY가 등록되어 있지 않습니다. "
            "앱 Settings -> Secrets에 키를 추가해 주세요."
        )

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

    cost_map = {
        "PRICE_LEVEL_FREE": 0,
        "PRICE_LEVEL_INEXPENSIVE": 12000,
        "PRICE_LEVEL_MODERATE": 25000,
        "PRICE_LEVEL_EXPENSIVE": 45000,
        "PRICE_LEVEL_VERY_EXPENSIVE": 80000,
    }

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
        payload = {"textQuery": q, "languageCode": "ko", "maxResultCount": 12}
        res = requests.post(url, headers=headers, json=payload, timeout=15)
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
            price_level = p.get("priceLevel", "")
            cost = cost_map.get(price_level, 12000 if "카페" in cat else 20000)
            score = round(rating * math.log10(review_count + 1), 3) if review_count > 0 else 0.0
            summary = p.get("editorialSummary", {}).get("text", "")

            rows.append({
                "city": city_name,
                "name": name,
                "lat": loc.get("latitude"),
                "lon": loc.get("longitude"),
                "cat": cat,
                "rating": rating,
                "review_count": review_count,
                "score": score,
                "cost": cost,
                "time": "90분",
                "query_tag": q,
                "summary": summary,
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

st.title("✈️ AI 여행 동선 & 예산 플래너")
st.caption("최단거리 2-opt 최적화 **1안/2안/3안 비교 지도** · **일차별 탭 보기** · **식당 보장 & 상세 설명**을 한 번에 확인하세요.")

df_all = load_data()
saved_cities = sorted(df_all["city"].dropna().unique().tolist()) if not df_all.empty else []

with st.container(border=True):
    st.subheader("1️⃣ 출발지 · 목적지 & 일정")
    r1c1, r1c2, r1c3 = st.columns([1, 1, 1])
    with r1c1:
        origin_city = st.text_input("🛫 출발지", value="서울").strip()
    with r1c2:
        dest_city = st.text_input(
            "🛬 목적지 (여행 도시)",
            value=saved_cities[0] if saved_cities else "오사카",
        ).strip()
    with r1c3:
        schedule_type = st.selectbox(
            "🗓️ 일정",
            ["당일치기 (0박 1일)", "1박 2일", "2박 3일", "3박 4일"],
            index=2,
        )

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
        hotel_move = st.selectbox(
            "🔄 숙소 이동 옵션",
            ["고정 숙소 (연박)", "일차별 숙소 이동 (동선 최적화)"],
        )
    with h3:
        total_budget = st.number_input(
            "💰 목표 총 예산 (원)",
            min_value=100000,
            max_value=50000000,
            value=max(600000, 400000 * int(num_people)),
            step=100000,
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
            st.session_state.active_city = dest_city
            st.session_state.show_results = True
            st.rerun()

# ==========================================
# 5. Step 2: 1안/2안/3안 지도 + 일차별 탭 보기 + 카드 리스트
# ==========================================
if st.session_state.show_results and st.session_state.active_city:
    df_all = load_data()
    city = st.session_state.active_city
    city_df = df_all[df_all["city"] == city].copy()

    if city_df.empty:
        st.warning(f"'{city}'에 대한 장소 데이터가 없습니다.")
        st.stop()

    if "summary" not in city_df.columns:
        city_df["summary"] = ""

    city_df["simple_cat"] = city_df.apply(
        lambda r: classify_simple_cat(r["cat"], r["query_tag"], r["name"]), axis=1
    )

    def group_priority(row):
        sc = row["simple_cat"]
        tag = str(row["query_tag"])
        p = 0
        if group_type in ["여자 개인", "친구들(여자)", "커플"]:
            if sc == "카페" or "소품샵" in tag:
                p -= 2
        elif group_type in ["남자 개인", "친구들(남자)"]:
            if sc == "맛집" or "야경" in tag or "전망대" in tag:
                p -= 2
        elif group_type in ["어르신 포함 가족", "대가족"]:
            if sc == "관광지" or sc == "맛집":
                p -= 2
        elif group_type == "자녀 포함 가족":
            if sc == "관광지":
                p -= 2
        return p

    city_df["pref"] = city_df.apply(group_priority, axis=1)
    slots = INTENSITY_SLOTS[intensity]
    visit_slots = [s for s in slots if "호텔" not in s]

    # 전체 기준 최적화 3안 생성
    all_plans = {}
    for pk in PLAN_STYLES.keys():
        all_plans[pk] = build_plan_trip(city_df, days, visit_slots, pk)

    st.markdown("---")
    st.subheader(f"📊 {city} 최적화 루트 비교 ({group_type} {int(num_people)}명 · {intensity} · {hotel_move})")

    # 1안 / 2안 / 3안 선택 라디오
    plan_choice = st.radio(
        "🗺️ 지도에서 강조할 동선 안 선택 (선택안은 굵은 실선, 나머지는 연한 점선)",
        list(PLAN_STYLES.keys()),
        horizontal=True,
    )
    st.caption(f"현재 선택: **{plan_choice}** — {PLAN_STYLES[plan_choice]['desc']}")

    # 일차별 보기 선택
    day_view_options = ["전체 일차 보기"] + [f"{d+1}일차 보기" for d in range(days)]
    day_view = st.radio("📅 일차 필터", day_view_options, horizontal=True)

    active_buckets = all_plans[plan_choice]

    # 경비 및 이동시간 산출 (선택한 안 기준)
    day_summaries = []
    total_dist_km = 0.0
    total_move_min = 0
    move_cost_per_person = 0
    food_act_per_person = 0

    for d, chunk in enumerate(active_buckets):
        d_dist, d_min, d_cost = 0.0, 0, 0
        legs = []
        if not chunk.empty:
            food_act_per_person += int(chunk["cost"].sum())
            for i in range(len(chunk)):
                if i == 0:
                    legs.append((0, "출발", 0))
                else:
                    p1, p2 = chunk.iloc[i - 1], chunk.iloc[i]
                    dk = haversine_km(p1["lat"], p1["lon"], p2["lat"], p2["lon"])
                    lm, lmode, lfare = estimate_leg(dk, transport_mode)
                    d_dist += dk
                    d_min += lm
                    d_cost += lfare
                    legs.append((lm, lmode, lfare))
        total_dist_km += d_dist
        total_move_min += d_min
        move_cost_per_person += d_cost
        day_summaries.append({"dist": d_dist, "min": d_min, "legs": legs})

    rooms_needed = max(1, math.ceil(int(num_people) / 2))
    hotel_per_night = HOTEL_TIERS[hotel_tier]["avg"]
    total_hotel_cost = nights * rooms_needed * hotel_per_night
    est_flight_pp = (120000 if "제주" in dest_city else 380000) * (3 if "비즈니스" in cabin_class else 1) if is_flight else 0
    total_flight_cost = est_flight_pp * int(num_people)
    total_food_act = food_act_per_person * int(num_people)
    total_move_cost = (move_cost_per_person * int(num_people)) if transport_mode != "자차/렌트" else move_cost_per_person
    grand_total = total_food_act + total_move_cost + total_hotel_cost + total_flight_cost
    per_person_grand = int(round(grand_total / max(1, int(num_people))))

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("1인 예상 총경비", f"{per_person_grand:,}원")
    m2.metric(f"전체 합산 ({int(num_people)}명)", f"{grand_total:,}원", delta=f"목표 대비 {total_budget - grand_total:+,}원")
    m3.metric("총 이동거리", f"{total_dist_km:.1f}km")
    m4.metric("총 이동시간", f"{total_move_min}분")

    # 지도 범례
    legend_items = []
    for pk, meta in PLAN_STYLES.items():
        if pk == plan_choice:
            legend_items.append(f"<span><b style='color:{meta['color']};'>━━</b> <b>{pk} (선택)</b></span>")
        else:
            legend_items.append(f"<span style='opacity:0.55;'><b style='color:{meta['color']};'>- - -</b> {pk}</span>")
    st.markdown(f"<div class='legend-box'>{''.join(legend_items)}</div>", unsafe_allow_html=True)

    # 지도 생성 (선택 안은 실선 + 번호 마커, 비선택 안은 연한 점선)
    # ※ 지도에 금액 표시는 하지 않고 날짜별 코스 카드에만 표시
    sample_df = pd.concat([c for c in active_buckets if not c.empty], ignore_index=True)
    m = folium.Map(
        location=[sample_df["lat"].mean(), sample_df["lon"].mean()],
        zoom_start=12,
        tiles="https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
        attr="Google Maps",
    )

    visible_days = list(range(days)) if day_view == "전체 일차 보기" else [int(day_view.replace("일차 보기", "")) - 1]

    # 1) 비선택 안(연한 점선) 먼저 그림
    for pk, buckets in all_plans.items():
        if pk == plan_choice:
            continue
        col = PLAN_STYLES[pk]["color"]
        for d in visible_days:
            if d < len(buckets) and not buckets[d].empty:
                coords = list(zip(buckets[d]["lat"], buckets[d]["lon"]))
                folium.PolyLine(
                    coords, color=col, weight=2.5, opacity=0.28, dash_array="6, 8", tooltip=f"{pk} · Day {d+1}"
                ).add_to(m)

    # 2) 선택 안(굵은 실선 + 번호 마커, 금액 미표시)
    sel_color = PLAN_STYLES[plan_choice]["color"]
    for d in visible_days:
        if d >= len(active_buckets) or active_buckets[d].empty:
            continue
        chunk = active_buckets[d]
        coords = list(zip(chunk["lat"], chunk["lon"]))
        folium.PolyLine(
            coords, color=sel_color, weight=5, opacity=0.92, tooltip=f"{plan_choice} · Day {d+1}"
        ).add_to(m)
        for idx, (_, row) in enumerate(chunk.iterrows(), 1):
            label = f"{idx}" if day_view != "전체 일차 보기" else f"D{d+1}-{idx}"
            w = 26 if day_view != "전체 일차 보기" else 38
            icon_html = (
                f'<div style="background:{sel_color};color:white;border-radius:999px;'
                f'width:{w}px;height:24px;text-align:center;line-height:24px;font-size:11px;'
                f'font-weight:700;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.35);">{label}</div>'
            )
            popup_html = (
                f"<b>Day {d+1}-{idx}. {row['name']}</b><br>"
                f"{row['simple_cat']} · {row['slot_name']}<br>"
                f"⭐ {row['rating']} (리뷰 {int(row['review_count']):,})"
            )
            folium.Marker(
                location=[row["lat"], row["lon"]],
                popup=popup_html,
                icon=folium.DivIcon(html=icon_html),
            ).add_to(m)

    st_folium(m, width=700, height=400, use_container_width=True, returned_objects=[])

    # 항공권 / 숙소 파트너스 영역
    with st.expander("💰 1인 기준 × 인원수 경비 상세 내역", expanded=False):
        cost_rows = [
            {"항목": "식비 · 카페 · 입장료", "1인 기준": f"{food_act_per_person:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_food_act:,}원"},
            {"항목": f"현지 교통 ({transport_mode})", "1인 기준": f"{move_cost_per_person:,}원", "수량": "차량 1대" if transport_mode == "자차/렌트" else f"{int(num_people)}명", "합계": f"{total_move_cost:,}원"},
        ]
        if nights > 0:
            cost_rows.append({"항목": f"숙박 ({hotel_tier}, {hotel_move})", "1인 기준": f"{int(total_hotel_cost/num_people):,}원", "수량": f"{nights}박 · {rooms_needed}실", "합계": f"{total_hotel_cost:,}원"})
        if is_flight:
            cost_rows.append({"항목": f"항공 ({origin_city}→{dest_city}, {cabin_class})", "1인 기준": f"{est_flight_pp:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_flight_cost:,}원"})
        st.dataframe(pd.DataFrame(cost_rows), use_container_width=True, hide_index=True)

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

    if nights > 0:
        with st.container(border=True):
            st.markdown(f"**🏨 [{city}] {hotel_tier} 숙소 예약 링크 ({hotel_move})**")
            if "이동" in hotel_move:
                for n_idx in range(nights):
                    ci = start_date + datetime.timedelta(days=n_idx)
                    co = ci + datetime.timedelta(days=1)
                    area_hint = ""
                    if n_idx < len(active_buckets) and not active_buckets[n_idx].empty:
                        area_hint = f" ({active_buckets[n_idx].iloc[-1]['name']} 인근)"
                    st.markdown(f"**{n_idx+1}박차{area_hint}: {ci} ~ {co}**")
                    for hl in build_hotel_links(city, ci, co, int(num_people), rooms_needed, hotel_tier)[:2]:
                        c_txt, c_btn = st.columns([3, 1])
                        with c_txt:
                            st.markdown(f"{hl['name']}")
                        with c_btn:
                            st.link_button("최저가 ↗", hl["url"], use_container_width=True)
            else:
                for hl in build_hotel_links(city, start_date, end_date, int(num_people), rooms_needed, hotel_tier):
                    c_txt, c_btn = st.columns([3, 1])
                    with c_txt:
                        st.markdown(f"**{hl['name']}**")
                        st.markdown(f"<span style='color:#6b7280;font-size:13px;'>{hl['desc']}</span>", unsafe_allow_html=True)
                    with c_btn:
                        st.link_button("최저가 보기 ↗", hl["url"], use_container_width=True)

    # 날짜별 코스 & 카드 (HTML 들여쓰기 코드블록 버그 수정 + 1~2줄 설명 + 금액 표시)
    st.subheader("🗓️ 날짜별 상세 코스 (설명 · 식당 안내 · 예상 비용)")
    for d in visible_days:
        if d >= len(active_buckets) or active_buckets[d].empty:
            continue
        chunk = active_buckets[d]
        cur_date = start_date + datetime.timedelta(days=d)
        weekday_kr = ["월", "화", "수", "목", "금", "토", "일"][cur_date.weekday()]
        ds = day_summaries[d]

        with st.expander(f"● {d+1}일차 · {cur_date.month}/{cur_date.day} ({weekday_kr}) {city} 코스  ·  {len(chunk)}곳", expanded=True):
            if nights > 0:
                hotel_label = f"{hotel_tier} (체크인 이동)" if "이동" in hotel_move and d > 0 else hotel_tier
                st.markdown(
                    f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div>"
                    f"<div><b>{hotel_label}</b> <span style='color:#6b7280;font-size:12px;'>({slots[0]})</span></div></div>",
                    unsafe_allow_html=True,
                )

            gmap_pts = []
            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                move_txt = f"이전 장소에서 {lmode} 약 {lm}분" if i > 0 else "첫 일정 출발"
                st.markdown(
                    f"<div class='route-row'><div class='route-dot' style='background:{sel_color};'>{i+1}</div>"
                    f"<div><b>{row['name']}</b> <span style='color:#6b7280;font-size:12px;'>· {row['slot_name']} · {move_txt}</span></div></div>",
                    unsafe_allow_html=True,
                )
                gmap_pts.append(urllib.parse.quote(f"{row['name']} {city}"))

            if nights > 0:
                end_label = f"{d+1}일차 새 숙소 체크인" if "이동" in hotel_move and d < days - 1 else f"{hotel_tier} 복귀"
                st.markdown(
                    f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div>"
                    f"<div><b>{end_label}</b> <span style='color:#6b7280;font-size:12px;'>(오늘 숙소)</span></div></div>",
                    unsafe_allow_html=True,
                )

            st.caption(f"{transport_mode} 기준 약 **{ds['dist']:.1f}km · {ds['min']}분** (2-opt 최단동선 최적화 적용)")
            if gmap_pts:
                st.link_button("구글 지도로 길찾기 ↗", "https://www.google.com/maps/dir/" + "/".join(gmap_pts), use_container_width=True)

            # 카드 리스트 (들여쓰기 없는 단일 문자열 HTML -> 코드블록 오작동 완전 제거)
            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                sc = row["simple_cat"]
                cat_cls = "badge-cat-food" if sc == "맛집" else ("badge-cat-cafe" if sc == "카페" else "badge-cat-tour")
                move_badge = f"<span class='badge badge-move'>{lmode} {lm}분</span>" if i > 0 else ""
                desc_text = make_place_description(row, city)
                card_html = (
                    f"<div class='place-card'>"
                    f"<div><span class='badge-num'>{i+1}</span><b>{row['name']}</b> &nbsp;"
                    f"<span style='color:#d97706;'>⭐ {row['rating']} ({int(row['review_count']):,})</span></div>"
                    f"<div style='margin-top:6px;'>"
                    f"<span class='badge {cat_cls}'>{sc}</span>"
                    f"<span class='badge badge-slot'>{row['slot_name']}</span>"
                    f"{move_badge}"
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
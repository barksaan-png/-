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
        margin-bottom: 12px;
        background-color: #ffffff;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .badge {
        display: inline-block;
        padding: 2px 9px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        margin-right: 6px;
        margin-bottom: 6px;
    }
    .badge-num { background: #6b4ce6; color: #fff; border-radius: 6px; padding: 2px 7px; font-weight: 700; margin-right: 6px; }
    .badge-cat { background: #e8f5e9; color: #2e7d32; }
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
    "{city} 감성 카페",
    "{city} 소품샵",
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

# 인원 구성 옵션 & 기본 인원수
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

# 일정 강도별 하루 슬롯 구성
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

# 숙소 옵션별 1박 단가 범위(원) 및 검색 키워드
HOTEL_TIERS = {
    "호텔 (30만원 이상)": {"min": 300000, "avg": 380000, "query": "럭셔리 호텔 5성급", "stars": "5"},
    "호텔 (30만원 이하)": {"min": 100000, "avg": 180000, "query": "가성비 호텔 3~4성급", "stars": "3,4"},
    "모텔": {"min": 50000, "avg": 85000, "query": "모텔 비즈니스호텔", "stars": "2,3"},
    "게스트하우스": {"min": 25000, "avg": 45000, "query": "게스트하우스 호스텔", "stars": "1,2"},
}

TRANSPORT_OPTIONS = [
    "버스/지하철 (먼 거리는 택시)",
    "자차/렌트",
    "택시 위주 대중교통",
    "도보 위주 (30분 이상)",
]

# ==========================================
# 2. 유틸리티 함수 (거리/시간/링크)
# ==========================================
def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def estimate_leg(dist_km, transport_mode):
    """두 지점 간 거리(km)와 이동수단으로 (소요분, 표기수단, 1인 추정교통비) 계산"""
    walk_min = dist_km / 4.2 * 60.0  # 도보 4.2km/h 기준
    # 공통 규칙: 30분 이하는 도보로 계산
    if walk_min <= 30.0:
        return max(3, int(round(walk_min))), "도보", 0

    if transport_mode == "도보 위주 (30분 이상)":
        return max(5, int(round(walk_min))), "도보", 0
    if transport_mode == "자차/렌트":
        drive_min = max(5, int(round((dist_km * 1.35) / 28.0 * 60.0)))
        fuel_est = int(round(dist_km * 250))  # 차량 유류/주차 간이 추정
        return drive_min, "자차/렌트", fuel_est
    if transport_mode == "택시 위주 대중교통":
        taxi_min = max(5, int(round((dist_km * 1.35) / 26.0 * 60.0)))
        fare = int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
        return taxi_min, "택시", fare
    # 기본: 버스/지하철 (먼 거리는 택시)
    if dist_km > 12.0:
        taxi_min = max(10, int(round((dist_km * 1.35) / 28.0 * 60.0)))
        fare = int(round(4800 + max(0.0, dist_km * 1.3 - 1.6) * 1100))
        return taxi_min, "택시(장거리)", fare
    transit_min = max(8, int(round((dist_km * 1.3) / 18.0 * 60.0 + 7)))
    return transit_min, "버스/지하철", 1500

def needs_flight(origin, destination):
    o = origin.strip()
    d = destination.strip()
    if not d or o == d:
        return False
    for kw in FLIGHT_DEST_KEYWORDS:
        if kw in d or kw in o:
            if kw in d and kw in o:
                return False
            return True
    return False

def classify_simple_cat(cat_text, query_tag):
    t = f"{cat_text} {query_tag}"
    if "카페" in t or "베이커리" in t or "디저트" in t:
        return "카페"
    if "맛집" in t or "식당" in t or "음식" in t or "레스토랑" in t or "바" in t:
        return "맛집"
    return "관광지"

def build_hotel_links(city, check_in, check_out, guests, rooms, tier_name):
    tier = HOTEL_TIERS[tier_name]
    q_city = urllib.parse.quote(f"{city} {tier['query']}")
    q_plain = urllib.parse.quote(city)
    ci = check_in.strftime("%Y-%m-%d")
    co = check_out.strftime("%Y-%m-%d")
    return [
        {
            "name": f"[아고다] {city} {tier_name} 검색 결과",
            "desc": f"{ci} ~ {co} · {guests}명 / 객실 {rooms}개 기준",
            "url": f"https://www.agoda.com/ko-kr/search?city={q_plain}&checkIn={ci}&checkOut={co}&adults={guests}&rooms={rooms}&cid={PARTNER_IDS['agoda_cid']}",
        },
        {
            "name": f"[트립닷컴] {city} {tier['query']} 최저가 비교",
            "desc": f"평점·후기순 정렬 · {tier_name} 예산대 필터",
            "url": f"https://kr.trip.com/hotels/list?keyword={q_city}&checkin={ci}&checkout={co}&adult={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}",
        },
        {
            "name": f"[구글 호텔] {city} {tier_name} 위치·시세 확인",
            "desc": f"지도 위치와 실제 1박 시세 빠르게 비교",
            "url": f"https://www.google.com/travel/hotels/{q_plain}?q={q_city}",
        },
    ]

def build_flight_links(origin, dest, dep_date, ret_date, guests, cabin_class):
    cabin_en = "Business" if "비즈니스" in cabin_class else "Economy"
    trip_cabin = "b" if "비즈니스" in cabin_class else "y"
    d1 = dep_date.strftime("%Y-%m-%d")
    d2 = ret_date.strftime("%Y-%m-%d")
    q_route = urllib.parse.quote(f"{origin} {dest} 항공권 {cabin_class}")
    return [
        {
            "name": f"[트립닷컴] {origin} → {dest} ({cabin_class}) 왕복 항공편",
            "desc": f"{d1} 출발 ~ {d2} 귀국 · {guests}명 기준 실시간 특가",
            "url": f"https://kr.trip.com/flights/?dcity={urllib.parse.quote(origin)}&acity={urllib.parse.quote(dest)}&ddate={d1}&rdate={d2}&triptype=rt&class={trip_cabin}&quantity={guests}&Allianceid={PARTNER_IDS['trip_alliance']}&SID={PARTNER_IDS['trip_sid']}",
        },
        {
            "name": f"[아고다] {origin} → {dest} ({cabin_class}) 항공 검색",
            "desc": f"숙소+항공 함께 비교하고 파트너스 혜택 적용",
            "url": f"https://www.agoda.com/ko-kr/flights?cid={PARTNER_IDS['agoda_cid']}",
        },
        {
            "name": f"[구글 플라이트] {origin} → {dest} {cabin_en} 최저가 달력",
            "desc": f"날짜별 가격 변동 추이 한눈에 보기",
            "url": f"https://www.google.com/travel/flights?q={q_route}",
        },
    ]

# ==========================================
# 3. Google Places API (API 키 방식) 수집 함수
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
            "places.priceLevel"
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
st.caption("인원·강도·이동수단·숙소·항공편을 반영해 **날짜별 직관 루트 지도 + 1인×인원수 정밀 예산 + 예약 링크**를 생성합니다.")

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

    # 항공 구간 자동 감지 시 좌석 등급 추가 창 노출
    is_flight = needs_flight(origin_city, dest_city)
    cabin_class = "이코노미"
    if is_flight:
        st.info(f"✈️ **{origin_city} → {dest_city}** 구간은 항공 이동이 포함됩니다. 좌석 등급을 선택해 주세요.")
        cabin_class = st.radio(
            "💺 항공 좌석 등급",
            ["이코노미", "비즈니스 이상"],
            horizontal=True,
        )

    st.divider()
    st.subheader("2️⃣ 인원 · 하루 강도 · 이동수단 · 숙소")

    p1, p2 = st.columns(2)
    with p1:
        group_type = st.selectbox("👥 인원 구성", list(GROUP_OPTIONS.keys()))
    with p2:
        default_cnt = GROUP_OPTIONS[group_type]
        num_people = st.number_input("👤 총 인원수 (명)", min_value=1, max_value=30, value=default_cnt, step=1)

    i1, i2 = st.columns(2)
    with i1:
        intensity = st.selectbox(
            "⏱️ 하루 일정 강도",
            ["기본", "부지런", "여유"],
            help="기본(5슬롯: 조식/휴식·점심·오후·저녁·심야) / 부지런(7슬롯) / 여유(5슬롯, 이동단축)",
        )
    with i2:
        transport_mode = st.selectbox(
            "🚗 이동수단 (30분 이하는 도보 계산)",
            TRANSPORT_OPTIONS,
        )

    h1, h2 = st.columns(2)
    with h1:
        hotel_tier = st.selectbox("🏨 숙소 등급 선택", list(HOTEL_TIERS.keys()))
    with h2:
        total_budget = st.number_input(
            "💰 목표 총 예산 (원, 전체 인원 기준)",
            min_value=100000,
            max_value=50000000,
            value=max(600000, 400000 * int(num_people)),
            step=100000,
        )

    if st.button("🚀 맞춤 루트 & 예산 분석 결과 보기", type="primary", use_container_width=True):
        if not dest_city:
            st.warning("목적지 도시 이름을 입력해 주세요.")
        else:
            if dest_city not in saved_cities:
                with st.spinner(f"📡 '{dest_city}'의 최신 구글 평점·리뷰 데이터를 실시간 수집 중입니다... (약 5초)"):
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
# 5. Step 2: 직관 루트 지도 + 날짜별 아코디언 + 카드 리스트 + 파트너스
# ==========================================
if st.session_state.show_results and st.session_state.active_city:
    df_all = load_data()
    city = st.session_state.active_city
    city_df = df_all[df_all["city"] == city].copy()

    if city_df.empty:
        st.warning(f"'{city}'에 대한 장소 데이터가 없습니다.")
        st.stop()

    city_df["simple_cat"] = city_df.apply(lambda r: classify_simple_cat(r["cat"], r["query_tag"]), axis=1)

    # 인원 유형 가중치 정렬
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
    city_df = city_df.sort_values(by=["pref", "score"], ascending=[True, False]).reset_index(drop=True)

    # 일정 강도별 실제 방문 장소 수 계산 (호텔 조식/휴식 제외)
    slots = INTENSITY_SLOTS[intensity]
    visit_slots = [s for s in slots if "호텔" not in s]
    places_per_day = len(visit_slots)
    needed_total = min(len(city_df), days * places_per_day)

    # 여유 모드일 경우 중심좌표 기준 가까운 곳 우선 선별
    if intensity == "여유":
        c_lat = city_df.head(needed_total)["lat"].mean()
        c_lon = city_df.head(needed_total)["lon"].mean()
        city_df["center_dist"] = city_df.apply(lambda r: haversine_km(c_lat, c_lon, r["lat"], r["lon"]), axis=1)
        city_df = city_df.sort_values(by=["center_dist", "score"], ascending=[True, False]).reset_index(drop=True)

    selected_df = city_df.head(needed_total).copy().reset_index(drop=True)

    # 날짜별 배분 + 북->남 자동 정렬
    day_buckets = []
    idx_ptr = 0
    for d in range(days):
        chunk = selected_df.iloc[idx_ptr : idx_ptr + places_per_day].copy()
        idx_ptr += places_per_day
        if not chunk.empty:
            chunk = chunk.sort_values(by="lat", ascending=False).reset_index(drop=True)
            chunk["slot_name"] = [visit_slots[i] if i < len(visit_slots) else "자유 일정" for i in range(len(chunk))]
        day_buckets.append(chunk)

    # 1인 기준 x 인원수 정밀 경비 산출
    food_act_per_person = int(selected_df["cost"].sum())
    move_cost_per_person = 0
    total_dist_km = 0.0
    total_move_min = 0

    day_summaries = []
    for d, chunk in enumerate(day_buckets):
        d_dist = 0.0
        d_min = 0
        d_cost = 0
        leg_infos = []
        if len(chunk) > 0:
            for i in range(len(chunk)):
                if i == 0:
                    leg_infos.append((0, "출발", 0))
                else:
                    p1, p2 = chunk.iloc[i - 1], chunk.iloc[i]
                    dk = haversine_km(p1["lat"], p1["lon"], p2["lat"], p2["lon"])
                    lm, lmode, lfare = estimate_leg(dk, transport_mode)
                    d_dist += dk
                    d_min += lm
                    d_cost += lfare
                    leg_infos.append((lm, lmode, lfare))
        total_dist_km += d_dist
        total_move_min += d_min
        move_cost_per_person += d_cost
        day_summaries.append({"dist": d_dist, "min": d_min, "legs": leg_infos})

    rooms_needed = max(1, math.ceil(int(num_people) / 2))
    hotel_per_night = HOTEL_TIERS[hotel_tier]["avg"]
    total_hotel_cost = nights * rooms_needed * hotel_per_night

    # 항공권 추정가 (1인 기준 x 인원수)
    est_flight_pp = 0
    if is_flight:
        base_f = 120000 if "제주" in dest_city else 380000
        est_flight_pp = base_f * (3 if "비즈니스" in cabin_class else 1)
    total_flight_cost = est_flight_pp * int(num_people)

    total_food_act = food_act_per_person * int(num_people)
    total_move_cost = (move_cost_per_person * int(num_people)) if transport_mode != "자차/렌트" else move_cost_per_person
    grand_total = total_food_act + total_move_cost + total_hotel_cost + total_flight_cost
    per_person_grand = int(round(grand_total / max(1, int(num_people))))

    st.markdown("---")
    st.subheader(f"📊 {city} 맞춤 루트 & 정밀 예산 ({group_type} {int(num_people)}명 · {intensity})")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("1인 예상 총경비", f"{per_person_grand:,}원")
    m2.metric(f"전체 합산 ({int(num_people)}명)", f"{grand_total:,}원", delta=f"목표 대비 {total_budget - grand_total:+,}원")
    m3.metric("총 이동거리", f"{total_dist_km:.1f}km")
    m4.metric("총 이동시간", f"{total_move_min}분")

    with st.expander("💰 1인 기준 × 인원수 경비 상세 내역", expanded=True):
        cost_rows = [
            {"항목": "식비 · 카페 · 입장료", "1인 기준": f"{food_act_per_person:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_food_act:,}원"},
            {"항목": f"현지 교통 ({transport_mode})", "1인 기준": f"{move_cost_per_person:,}원", "수량": "차량 1대" if transport_mode == "자차/렌트" else f"{int(num_people)}명", "합계": f"{total_move_cost:,}원"},
        ]
        if nights > 0:
            cost_rows.append({"항목": f"숙박 ({hotel_tier})", "1인 기준": f"{int(total_hotel_cost/num_people):,}원", "수량": f"{nights}박 · {rooms_needed}실", "합계": f"{total_hotel_cost:,}원"})
        if is_flight:
            cost_rows.append({"항목": f"항공 ({origin_city}→{dest_city}, {cabin_class})", "1인 기준": f"{est_flight_pp:,}원", "수량": f"{int(num_people)}명", "합계": f"{total_flight_cost:,}원"})
        st.dataframe(pd.DataFrame(cost_rows), use_container_width=True, hide_index=True)

    # 항공권 파트너스 리스트업 (항공 구간 해당 시)
    if is_flight:
        with st.container(border=True):
            st.markdown(f"**✈️ [{origin_city} → {dest_city}] {cabin_class} 항공편 검색 & 예약 링크**")
            fl_links = build_flight_links(origin_city, dest_city, start_date, end_date, int(num_people), cabin_class)
            for fl in fl_links:
                c_txt, c_btn = st.columns([3, 1])
                with c_txt:
                    st.markdown(f"**{fl['name']}**")
                    st.markdown(f"<span style='color:#6b7280;font-size:13px;'>{fl['desc']}</span>", unsafe_allow_html=True)
                with c_btn:
                    st.link_button("검색/예약 ↗", fl["url"], use_container_width=True)

    # 숙소 파트너스 리스트업
    if nights > 0:
        with st.container(border=True):
            st.markdown(f"**🏨 [{city}] {hotel_tier} 숙소 검색 & 예약 링크 ({start_date} ~ {end_date})**")
            ht_links = build_hotel_links(city, start_date, end_date, int(num_people), rooms_needed, hotel_tier)
            for hl in ht_links:
                c_txt, c_btn = st.columns([3, 1])
                with c_txt:
                    st.markdown(f"**{hl['name']}**")
                    st.markdown(f"<span style='color:#6b7280;font-size:13px;'>{hl['desc']}</span>", unsafe_allow_html=True)
                with c_btn:
                    st.link_button("최저가 보기 ↗", hl["url"], use_container_width=True)

    # 지도 (레퍼런스 스타일)
    colors = ["#6b4ce6", "#e53935", "#1e88e5", "#2e7d32"]
    first_row = selected_df.iloc[0]
    m = folium.Map(
        location=[first_row["lat"], first_row["lon"]],
        zoom_start=12,
        tiles="https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
        attr="Google Maps",
    )
    for d, chunk in enumerate(day_buckets):
        if chunk.empty:
            continue
        col = colors[d % len(colors)]
        coords = list(zip(chunk["lat"], chunk["lon"]))
        folium.PolyLine(coords, color=col, weight=4, opacity=0.85, tooltip=f"Day {d+1}").add_to(m)
        for idx, (_, row) in enumerate(chunk.iterrows(), 1):
            icon_html = f'<div style="background:{col};color:white;border-radius:50%;width:26px;height:26px;text-align:center;line-height:26px;font-weight:700;border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.3);">{idx}</div>'
            folium.Marker(
                location=[row["lat"], row["lon"]],
                popup=f"<b>Day {d+1}-{idx}. {row['name']}</b><br>{row['slot_name']}<br>⭐ {row['rating']} ({int(row['review_count']):,})<br>1인 약 {int(row['cost']):,}원",
                icon=folium.DivIcon(html=icon_html),
            ).add_to(m)

    st_folium(m, width=700, height=380, use_container_width=True, returned_objects=[])

    # 상단 카테고리 필터 칩
    n_all = len(selected_df)
    n_tour = int((selected_df["simple_cat"] == "관광지").sum())
    n_food = int((selected_df["simple_cat"] == "맛집").sum())
    n_cafe = int((selected_df["simple_cat"] == "카페").sum())
    cat_filter = st.radio(
        "카테고리 필터",
        [f"전체 {n_all}", f"관광지 {n_tour}", f"맛집 {n_food}", f"카페 {n_cafe}"],
        horizontal=True,
        label_visibility="collapsed",
    )
    selected_cat = cat_filter.split(" ")[0]

    # 날짜별 아코디언 타임라인 (레퍼런스 이미지 구조)
    st.subheader("🗓️ 날짜별 코스 (눌러서 타임라인 확인)")
    for d, chunk in enumerate(day_buckets):
        if chunk.empty:
            continue
        cur_date = start_date + datetime.timedelta(days=d)
        weekday_kr = ["월", "화", "수", "목", "금", "토", "일"][cur_date.weekday()]
        ds = day_summaries[d]
        col = colors[d % len(colors)]

        with st.expander(f"● {cur_date.month}/{cur_date.day} ({weekday_kr}) {city} 코스  ·  {len(chunk)}곳", expanded=(d == 0)):
            # 출발 숙소
            if nights > 0:
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{hotel_tier}</b> <span style='color:#6b7280;font-size:12px;'>({slots[0]})</span></div></div>", unsafe_allow_html=True)

            # 각 경유지
            gmap_pts = []
            for i, (_, row) in enumerate(chunk.iterrows()):
                lm, lmode, _ = ds["legs"][i]
                move_txt = f"이전 장소에서 {lmode} 약 {lm}분" if i > 0 else "첫 일정 출발"
                st.markdown(
                    f"<div class='route-row'><div class='route-dot' style='background:{col};'>{i+1}</div>"
                    f"<div><b>{row['name']}</b> <span style='color:#6b7280;font-size:12px;'>· {row['slot_name']} · {move_txt}</span></div></div>",
                    unsafe_allow_html=True,
                )
                gmap_pts.append(urllib.parse.quote(f"{row['name']} {city}"))

            if nights > 0:
                st.markdown(f"<div class='route-row'><div class='route-dot' style='background:#0284c7;'>숙</div><div><b>{hotel_tier} 복귀</b> <span style='color:#6b7280;font-size:12px;'>(오늘 숙소)</span></div></div>", unsafe_allow_html=True)

            st.caption(f"{transport_mode} 기준 약 **{ds['dist']:.1f}km · {ds['min']}분** (휴식 시간 제외 · 북→남 자동 정렬)")
            if gmap_pts:
                gmap_dir_url = "https://www.google.com/maps/dir/" + "/".join(gmap_pts)
                st.link_button("구글 지도로 길찾기 ↗", gmap_dir_url, use_container_width=True)

            # 카드형 상세 리스트
            for i, (_, row) in enumerate(chunk.iterrows()):
                if selected_cat != "전체" and row["simple_cat"] != selected_cat:
                    continue
                lm, lmode, lfare = ds["legs"][i]
                move_badge = f"<span class='badge badge-move'>{lmode} {lm}분</span>" if i > 0 else ""
                st.markdown(
                    f"""
                    <div class="place-card">
                        <div><span class="badge-num">{i+1}</span><b>{row['name']}</b> &nbsp;<span style="color:#d97706;">⭐ {row['rating']} ({int(row['review_count']):,})</span></div>
                        <div style="margin-top:6px;">
                            <span class="badge badge-cat">{row['simple_cat']}</span>
                            <span class="badge badge-slot">{row['slot_name']}</span>
                            {move_badge}
                            <span class="badge badge-cost">1인 약 {int(row['cost']):,}원</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                bc1, bc2 = st.columns(2)
                q_place = urllib.parse.quote(f"{row['name']} {city}")
                with bc1:
                    st.link_button("구글맵에서 보기 ↗", f"https://www.google.com/maps/search/?api=1&query={q_place}", use_container_width=True)
                with bc2:
                    st.link_button("구글 검색 ↗", f"https://www.google.com/search?q={q_place}", use_container_width=True)

    st.divider()
    st.link_button("🧳 여행 필수 준비물 특가 보러가기 (쿠팡)", PARTNER_IDS["coupang_link"], use_container_width=True)
    st.caption("※ 본 페이지에는 제휴 마케팅 링크가 포함되어 있으며, 구매·예약 시 일정 수수료를 제공받을 수 있습니다.")
import math
import os
import folium
import google.auth
from google.auth.transport.requests import Request
import pandas as pd
import requests
import streamlit as st
from streamlit_folium import st_folium

st.set_page_config(page_title="AI 여행 동선 & 예산 플래너", page_icon="✈️", layout="centered")

# ==========================================
# 1. 기본 설정 및 파트너스 링크 관리
# ==========================================
PROJECT_ID = "project-87ada516-9994-47b8-ba1"
DATA_FILE = "places.csv"

AFFILIATE_LINKS = {
    "hotel_agoda": "https://www.agoda.com/?cid=YOUR_PARTNER_ID",
    "pass_trip": "https://kr.trip.com/?Allianceid=YOUR_ALLIANCE_ID&SID=YOUR_SID",
    "tour_mrt": "https://www.myrealtrip.com/?partner=YOUR_PARTNER_ID",
    "prep_coupang": "https://link.coupang.com/a/YOUR_PARTNER_ID",
}

QUERY_TEMPLATES = [
    "{city} 맛집",
    "{city} 감성 카페",
    "{city} 소품샵",
    "{city} 야경 전망대",
    "{city} 관광지",
]

# ==========================================
# 2. Google Places API (ADC 인증) 실시간 수집 함수
# ==========================================
def get_credentials():
    creds, default_proj = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    return creds, (PROJECT_ID or default_proj)

def fetch_and_save_city(city_name):
    creds, active_proj = get_credentials()
    if not creds.valid:
        creds.refresh(Request())

    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {creds.token}",
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.location,"
            "places.rating,places.userRatingCount,places.primaryTypeDisplayName,"
            "places.priceLevel"
        ),
    }
    if active_proj:
        headers["X-Goog-User-Project"] = active_proj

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
    return new_count

def load_data():
    if os.path.exists(DATA_FILE):
        return pd.read_csv(DATA_FILE)
    return pd.DataFrame()

# ==========================================
# 3. 화면 구성 (Step 1: 옵션 선택 먼저)
# ==========================================
if "show_results" not in st.session_state:
    st.session_state.show_results = False
if "active_city" not in st.session_state:
    st.session_state.active_city = None

st.title("✈️ AI 전 지역 여행 동선 & 예산 플래너")
st.caption("원하는 **어느 도시든** 입력하면 구글 평점·리뷰 기반으로 **최적 동선 지도 + 예상 경비 + 예약 링크**를 생성합니다.")

df_all = load_data()
saved_cities = sorted(df_all["city"].dropna().unique().tolist()) if not df_all.empty else []

with st.container(border=True):
    st.subheader("1️⃣ 여행 지역 & 옵션 선택")
    c1, c2 = st.columns(2)
    with c1:
        city_input = st.text_input(
            "🌍 여행 도시 직접 입력 (예: 오사카, 제주, 방콕, 파리)",
            value=saved_cities[0] if saved_cities else "오사카",
        ).strip()
        if saved_cities:
            st.caption(f"💾 저장된 도시: {', '.join(saved_cities)}")
        style_pref = st.selectbox(
            "🎯 여행 스타일",
            ["인기/평점 TOP 중심", "카페·소품샵·감성", "맛집·야경·액티비티", "가성비 코스"],
        )
    with c2:
        schedule_type = st.selectbox(
            "🗓️ 일정",
            ["당일치기 (0박 1일)", "1박 2일", "2박 3일", "3박 4일"],
        )
        total_budget = st.number_input(
            "💰 총 예산 (원, 항공권 제외)",
            min_value=50000,
            max_value=10000000,
            value=600000,
            step=50000,
        )

    c3, c4 = st.columns(2)
    with c3:
        gender = st.selectbox("👤 성별", ["여성", "남성", "혼성 / 커플 / 친구"])
    with c4:
        age_group = st.selectbox("🎂 나이대", ["20대", "30대", "40대", "50대 이상"])

    if st.button("🚀 맞춤 동선 & 예산 분석 결과 보기", type="primary", use_container_width=True):
        if not city_input:
            st.warning("여행할 도시 이름을 입력해 주세요.")
        else:
            if city_input not in saved_cities:
                with st.spinner(f"📡 '{city_input}'의 최신 구글 평점·리뷰 데이터를 실시간 수집 중입니다... (약 5초)"):
                    try:
                        added = fetch_and_save_city(city_input)
                        st.success(f"'{city_input}' 장소 {added}개를 새로 수집해 저장했습니다!")
                    except Exception as e:
                        st.error(f"데이터 수집 중 오류가 발생했습니다: {e}")
                        st.stop()
            st.session_state.active_city = city_input
            st.session_state.show_results = True
            st.rerun()

# ==========================================
# 4. Step 2: 지도 · 상세 일정 · 예상 경비 · 바로 결제
# ==========================================
if st.session_state.show_results and st.session_state.active_city:
    df_all = load_data()
    city = st.session_state.active_city
    city_df = df_all[df_all["city"] == city].copy()

    if city_df.empty:
        st.warning(f"'{city}'에 대한 장소 데이터가 없습니다.")
        st.stop()

    st.markdown("---")
    nights_map = {"당일치기 (0박 1일)": 0, "1박 2일": 1, "2박 3일": 2, "3박 4일": 3}
    nights = nights_map[schedule_type]
    days = nights + 1

    daily_budget = total_budget // days
    rec_hotel_per_night = (int(total_budget * 0.4) // nights) if nights > 0 else 0
    local_daily_budget = ((total_budget - int(total_budget * 0.4)) // days) if nights > 0 else daily_budget

    st.subheader(f"2️⃣ {city} 맞춤 분석 결과 ({gender} · {age_group} · {style_pref} · {schedule_type})")
    m1, m2, m3 = st.columns(3)
    m1.metric("하루 평균 예산", f"{daily_budget:,}원")
    m2.metric("1박 숙박 적정가", f"{rec_hotel_per_night:,}원" if nights > 0 else "숙박 없음")
    m3.metric("하루 현지 경비", f"{local_daily_budget:,}원")

    # 여행 스타일 + 성별/나이대 가중치 반영 정렬
    max_places = min(len(city_df), days * 4)

    def calc_pref_priority(row):
        tag = str(row["query_tag"])
        p = 0
        if style_pref == "카페·소품샵·감성":
            p += 0 if ("카페" in tag or "소품샵" in tag) else 2
        elif style_pref == "맛집·야경·액티비티":
            p += 0 if ("맛집" in tag or "야경" in tag or "전망대" in tag) else 2

        if gender == "여성" and age_group in ["20대", "30대"]:
            if "카페" in tag or "소품샵" in tag:
                p -= 1
        elif gender == "남성":
            if "맛집" in tag or "야경" in tag or "전망대" in tag:
                p -= 1
        if age_group in ["40대", "50대 이상"]:
            if "관광지" in tag or "맛집" in tag:
                p -= 1
        return p

    if style_pref == "가성비 코스":
        city_df = city_df.sort_values(by=["cost", "score"], ascending=[True, False])
    else:
        city_df["pref"] = city_df.apply(calc_pref_priority, axis=1)
        city_df = city_df.sort_values(by=["pref", "score"], ascending=[True, False])

    selected_df = city_df.head(max_places).reset_index(drop=True)

    # 바로 결제 / 예약 영역 (전면 노출)
    with st.container(border=True):
        st.markdown(f"**🛒 [{city} 맞춤 코스] 바로 예약 & 결제하기**")
        b1, b2, b3 = st.columns(3)
        with b1:
            st.link_button("🏨 숙소 최저가 결제", AFFILIATE_LINKS["hotel_agoda"], use_container_width=True)
        with b2:
            st.link_button("🎫 패스·티켓 할인 확인 (트립닷컴)", AFFILIATE_LINKS["pass_trip"], use_container_width=True)
        with b3:
            st.link_button("🗺️ 투어·맛집 예약", AFFILIATE_LINKS["tour_mrt"], use_container_width=True)

    # 구글맵 한글 타일 지도
    first_row = selected_df.iloc[0]
    m = folium.Map(
        location=[first_row["lat"], first_row["lon"]],
        zoom_start=12,
        tiles="https://mt1.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}",
        attr="Google Maps",
    )
    colors = ["blue", "red", "green", "purple"]
    per_day = max(1, len(selected_df) // days)

    for d in range(days):
        day_slice = selected_df.iloc[d * per_day : (d + 1) * per_day] if d < days - 1 else selected_df.iloc[d * per_day :]
        if day_slice.empty:
            continue
        coords = list(zip(day_slice["lat"], day_slice["lon"]))
        folium.PolyLine(coords, color=colors[d % len(colors)], weight=4, opacity=0.85, tooltip=f"{d+1}일차").add_to(m)
        for idx, (_, row) in enumerate(day_slice.iterrows(), 1):
            folium.Marker(
                location=[row["lat"], row["lon"]],
                popup=f"<b>Day {d+1}-{idx}. {row['name']}</b><br>⭐ {row['rating']} (리뷰 {int(row['review_count']):,})<br>약 {int(row['cost']):,}원",
                icon=folium.Icon(color=colors[d % len(colors)], icon="info-sign"),
            ).add_to(m)

    st_folium(m, width=700, height=400, use_container_width=True)

    # 상세 일정표
    st.subheader("🗓️ 상세 일정 & 예상 경비 (구글 평점 랭크)")
    rows = []
    for idx, (_, row) in enumerate(selected_df.iterrows(), 1):
        day_num = min(days, ((idx - 1) // per_day) + 1)
        rank_badge = f"⭐ TOP {int(row['rank'])}" if int(row["rank"]) <= 5 else f"{int(row['rank'])}위"
        rows.append({
            "일차": f"Day {day_num}",
            "장소": row["name"],
            "구글 랭크": rank_badge,
            "평점(리뷰)": f"⭐ {row['rating']} ({int(row['review_count']):,})",
            "카테고리": row["cat"],
            "예상비용(원)": int(row["cost"]),
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    est_total = int(selected_df["cost"].sum())
    st.caption(f"코스 입장료/식비 합계 추정: **{est_total:,}원** (목표 현지 예산: {local_daily_budget * days:,}원)")

    st.link_button("🧳 여행 필수 준비물 특가 보러가기 (쿠팡)", AFFILIATE_LINKS["prep_coupang"], use_container_width=True)
    st.caption("※ 본 페이지에는 제휴 마케팅 링크가 포함되어 있으며, 구매·예약 시 일정 수수료를 제공받을 수 있습니다.")
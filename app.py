
import os
import json
import re
import time
import base64
import random

import requests
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser


load_dotenv()

try:
    if "OPENAI_API_KEY" in st.secrets:
        os.environ["OPENAI_API_KEY"] = st.secrets["OPENAI_API_KEY"]
except Exception:
    pass


client = OpenAI()

# 이미지 생성 기본값 고정
IMAGE_MODEL = "gpt-image-2"
IMAGE_SIZE = "1024x640"
IMAGE_QUALITY = "low"
IMAGE_OUTPUT_FORMAT = "jpeg"
IMAGE_OUTPUT_COMPRESSION = 70


PLAN_PROMPT = """
너는 한국 패션 스타일리스트이자 이미지 생성 프롬프트 전문가야.

아래 날씨 정보와 사용자 조건을 보고, 예시처럼 "코디 보드(flat lay outfit board)" 형태의 이미지를 만들기 위한
코디 기획안을 {image_count}개 작성해줘.

출력 규칙:
- 반드시 JSON 배열만 출력
- 코드블록 금지
- 설명 문장 금지
- 각 항목은 아래 형식

[
  {{
    "title": "코디 제목(한국어)",
    "summary": "짧은 설명(한국어)",
    "image_prompt": "이미지 생성용 영어 프롬프트"
  }}
]

image_prompt 작성 규칙:
- 반드시 영어
- single outfit board / flat lay collage 스타일
- clean Korean Pinterest fashion board style
- modern, trendy, youthful Korean fashion
- neat e-commerce coordination board
- clothes only, no person, no mannequin, no face, no hands
- top, bottom, shoes, bag, optional accessory included
- soft solid pastel background
- neatly arranged cutout clothing items
- no text, no watermark, no logo
- not old-fashioned
- must reflect weather, style, gender, fit preference
- should look like a stylish Korean online shopping / Pinterest coordination board
- should be visually similar to a clean fashion collage, not a random photo
- use a horizontal outfit board composition suitable for 1024x640 image size

추가 지시:
- 각 코디는 서로 다르게
- 색감, 아이템 조합, 분위기를 조금씩 다르게
- 너무 과장된 하이패션 말고 실제로 입을 만한 코디
- 사용자가 "출근룩/오피스룩"을 고르면 더 깔끔하고 실용적으로
- "다른 추천" 힌트가 있으면 이전보다 다른 무드로

날씨 정보:
{weather_summary}

스타일:
{styles}

성별:
{gender}

핏 선호:
{fit_preference}

추가 요청:
{custom_request}

다른 추천 힌트:
{refresh_hint}
"""


WEATHER_CODE_MAP = {
    0: "맑음",
    1: "대체로 맑음",
    2: "부분적으로 흐림",
    3: "흐림",
    45: "안개",
    48: "서리 안개",
    51: "약한 이슬비",
    53: "이슬비",
    55: "강한 이슬비",
    61: "약한 비",
    63: "비",
    65: "강한 비",
    71: "약한 눈",
    73: "눈",
    75: "강한 눈",
    80: "약한 소나기",
    81: "소나기",
    82: "강한 소나기",
    95: "뇌우",
}


def init_page():
    st.set_page_config(
        page_title="코디해줘",
        page_icon="👗",
        layout="wide"
    )
    st.title("👗 코디해줘")
    st.caption("날씨와 스타일 조건에 맞는 코디 보드 이미지를 생성해주는 웹사이트")


def init_session_state():
    defaults = {
        "weather_data": None,
        "weather_summary": "",
        "display_name": "",
        "plans": [],
        "images": [],
        "refresh_count": 0,
        "last_options": {},
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get_llm(model_name):
    return ChatOpenAI(
        model=model_name,
        temperature=0.7
    )


def get_fixed_city(city_name):
    city = city_name.strip().replace(" ", "").lower()

    fixed_cities = {
        "서울": {"name": "서울", "country": "대한민국", "latitude": 37.5665, "longitude": 126.9780},
        "서울시": {"name": "서울", "country": "대한민국", "latitude": 37.5665, "longitude": 126.9780},
        "서울특별시": {"name": "서울", "country": "대한민국", "latitude": 37.5665, "longitude": 126.9780},
        "seoul": {"name": "Seoul", "country": "South Korea", "latitude": 37.5665, "longitude": 126.9780},

        "부산": {"name": "부산", "country": "대한민국", "latitude": 35.1796, "longitude": 129.0756},
        "busan": {"name": "Busan", "country": "South Korea", "latitude": 35.1796, "longitude": 129.0756},

        "제주": {"name": "제주", "country": "대한민국", "latitude": 33.4996, "longitude": 126.5312},
        "제주시": {"name": "제주", "country": "대한민국", "latitude": 33.4996, "longitude": 126.5312},
        "jeju": {"name": "Jeju", "country": "South Korea", "latitude": 33.4996, "longitude": 126.5312},

        "인천": {"name": "인천", "country": "대한민국", "latitude": 37.4563, "longitude": 126.7052},
        "incheon": {"name": "Incheon", "country": "South Korea", "latitude": 37.4563, "longitude": 126.7052},

        "대구": {"name": "대구", "country": "대한민국", "latitude": 35.8714, "longitude": 128.6014},
        "daegu": {"name": "Daegu", "country": "South Korea", "latitude": 35.8714, "longitude": 128.6014},

        "광주": {"name": "광주", "country": "대한민국", "latitude": 35.1595, "longitude": 126.8526},
        "gwangju": {"name": "Gwangju", "country": "South Korea", "latitude": 35.1595, "longitude": 126.8526},

        "대전": {"name": "대전", "country": "대한민국", "latitude": 36.3504, "longitude": 127.3845},
        "daejeon": {"name": "Daejeon", "country": "South Korea", "latitude": 36.3504, "longitude": 127.3845},

        "울산": {"name": "울산", "country": "대한민국", "latitude": 35.5384, "longitude": 129.3114},
        "ulsan": {"name": "Ulsan", "country": "South Korea", "latitude": 35.5384, "longitude": 129.3114},

        "수원": {"name": "수원", "country": "대한민국", "latitude": 37.2636, "longitude": 127.0286},
        "suwon": {"name": "Suwon", "country": "South Korea", "latitude": 37.2636, "longitude": 127.0286},
    }

    return fixed_cities.get(city)


@st.cache_data(show_spinner=False)
def search_city(city_name):
    url = "https://geocoding-api.open-meteo.com/v1/search"

    params = {
        "name": city_name,
        "count": 5,
        "language": "ko",
        "format": "json"
    }

    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()

    data = response.json()
    return data.get("results", [])


@st.cache_data(show_spinner=False)
def get_weather(latitude, longitude, days):
    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max",
        "timezone": "auto",
        "forecast_days": days
    }

    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()

    return response.json()


def make_weather_summary(weather_data, period_label):
    daily = weather_data["daily"]

    dates = daily["time"]
    max_temps = daily["temperature_2m_max"]
    min_temps = daily["temperature_2m_min"]
    rain_probs = daily.get("precipitation_probability_max", [])
    rain_sums = daily.get("precipitation_sum", [])
    wind_speeds = daily.get("wind_speed_10m_max", [])
    weather_codes = daily["weather_code"]

    avg_max = round(sum(max_temps) / len(max_temps), 1)
    avg_min = round(sum(min_temps) / len(min_temps), 1)
    highest = max(max_temps)
    lowest = min(min_temps)
    max_rain_prob = max(rain_probs) if rain_probs else 0
    total_rain = round(sum(rain_sums), 1) if rain_sums else 0
    max_wind = max(wind_speeds) if wind_speeds else 0

    weather_names = [WEATHER_CODE_MAP.get(code, str(code)) for code in weather_codes]
    common_weather = ", ".join(sorted(set(weather_names)))

    detail_lines = []

    for i in range(len(dates)):
        rain_prob = rain_probs[i] if rain_probs else 0
        rain_sum = rain_sums[i] if rain_sums else 0
        wind_speed = wind_speeds[i] if wind_speeds else 0

        detail_lines.append(
            f"- {dates[i]}: {WEATHER_CODE_MAP.get(weather_codes[i], weather_codes[i])}, "
            f"최고 {max_temps[i]}℃ / 최저 {min_temps[i]}℃, "
            f"강수확률 {rain_prob}%, 강수량 {rain_sum}mm, 최대풍속 {wind_speed}km/h"
        )

    return f"""
기간: {period_label}

전체 요약:
- 평균 최고기온: {avg_max}℃
- 평균 최저기온: {avg_min}℃
- 가장 높은 기온: {highest}℃
- 가장 낮은 기온: {lowest}℃
- 최대 강수확률: {max_rain_prob}%
- 예상 총 강수량: {total_rain}mm
- 최대 풍속: {max_wind}km/h
- 주요 날씨: {common_weather}

일별 날씨:
{chr(10).join(detail_lines)}
"""


def show_weather_table(weather_data):
    daily = weather_data["daily"]
    rows = []

    for i in range(len(daily["time"])):
        rows.append({
            "날짜": daily["time"][i],
            "날씨": WEATHER_CODE_MAP.get(daily["weather_code"][i], daily["weather_code"][i]),
            "최고기온(℃)": daily["temperature_2m_max"][i],
            "최저기온(℃)": daily["temperature_2m_min"][i],
            "강수확률(%)": daily["precipitation_probability_max"][i],
            "강수량(mm)": daily["precipitation_sum"][i],
            "최대풍속(km/h)": daily["wind_speed_10m_max"][i],
        })

    st.dataframe(rows, use_container_width=True)


def extract_json_array(text):
    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"\[\s*\{.*\}\s*\]", text, re.DOTALL)
    if match:
        return json.loads(match.group(0))

    raise ValueError("JSON 배열을 찾지 못했습니다.")


def generate_outfit_plans(
    weather_summary,
    styles,
    gender,
    fit_preference,
    custom_request,
    model_name,
    image_count=10,
    refresh_hint=""
):
    llm = get_llm(model_name)

    prompt = ChatPromptTemplate.from_messages([
        ("user", PLAN_PROMPT)
    ])

    chain = prompt | llm | StrOutputParser()

    result = chain.invoke({
        "weather_summary": weather_summary,
        "styles": ", ".join(styles),
        "gender": gender,
        "fit_preference": fit_preference,
        "custom_request": custom_request,
        "image_count": image_count,
        "refresh_hint": refresh_hint
    })

    return extract_json_array(result)


def generate_single_image(prompt):
    response = client.images.generate(
        model=IMAGE_MODEL,
        prompt=prompt,
        size=IMAGE_SIZE,
        quality=IMAGE_QUALITY,
        output_format=IMAGE_OUTPUT_FORMAT,
        output_compression=IMAGE_OUTPUT_COMPRESSION,
        n=1,
    )
    return response.data[0].b64_json


def generate_images_from_plans(plans):
    generated = []

    progress_bar = st.progress(0)
    status_box = st.empty()

    total = len(plans)

    for idx, plan in enumerate(plans, start=1):
        title = plan.get("title", f"코디 {idx}")
        summary = plan.get("summary", "")
        image_prompt = plan.get("image_prompt", "")

        status_box.info(f"{idx}/{total} 생성 중: {title}")

        try:
            b64_image = generate_single_image(prompt=image_prompt)
            image_bytes = base64.b64decode(b64_image)

            generated.append({
                "title": title,
                "summary": summary,
                "prompt": image_prompt,
                "image_bytes": image_bytes,
            })

        except Exception as e:
            generated.append({
                "title": title,
                "summary": f"이미지 생성 실패: {e}",
                "prompt": image_prompt,
                "image_bytes": None,
            })

        progress_bar.progress(idx / total)

    status_box.success("코디 이미지 생성 완료")
    time.sleep(0.5)
    progress_bar.empty()
    status_box.empty()

    return generated


def get_refresh_hint(refresh_count):
    hints = [
        "slightly trendier and younger mood",
        "more polished Korean office casual mood",
        "different color palette",
        "different silhouette and styling balance",
        "cleaner and more modern shopping board mood",
        "more wearable daily outfit mood",
        "more feminine Korean mood",
        "more minimal and refined mood",
        "more casual and relaxed mood",
    ]

    return f"{random.choice(hints)}, refresh number {refresh_count}, seed {time.time()}"


def run_generation(
    city_name,
    period,
    styles,
    gender,
    fit_preference,
    custom_request,
    model_name,
    image_count,
    refresh_hint,
    refresh_count=0,
    reuse_weather=False
):
    if not city_name.strip():
        st.warning("지역을 입력해주세요.")
        return

    if not styles:
        st.warning("스타일을 최소 1개 이상 선택해주세요.")
        return

    if reuse_weather and st.session_state.weather_data:
        weather_data = st.session_state.weather_data
        weather_summary = st.session_state.weather_summary
        display_name = st.session_state.display_name
    else:
        with st.spinner("지역 정보를 찾는 중..."):
            fixed_city = get_fixed_city(city_name)

            if fixed_city:
                selected_city = fixed_city
            else:
                cities = search_city(city_name)

                if not cities:
                    st.error("지역을 찾지 못했습니다. 예: 서울, Seoul, 부산, Busan처럼 입력해보세요.")
                    return

                selected_city = cities[0]

        latitude = selected_city["latitude"]
        longitude = selected_city["longitude"]
        display_name = f"{selected_city.get('name', city_name)}, {selected_city.get('country', '')}"

        if period == "이번 주":
            days = 7
            period_label = "이번 주 7일 예보"
        else:
            days = 16
            period_label = "이번 달 참고용 16일 예보"

        with st.spinner("날씨 정보를 가져오는 중..."):
            weather_data = get_weather(latitude, longitude, days)

        weather_summary = make_weather_summary(weather_data, period_label)

    with st.spinner("GPT가 코디 구성을 만드는 중..."):
        plans = generate_outfit_plans(
            weather_summary=weather_summary,
            styles=styles,
            gender=gender,
            fit_preference=fit_preference,
            custom_request=custom_request,
            model_name=model_name,
            image_count=image_count,
            refresh_hint=refresh_hint
        )

    generated_images = generate_images_from_plans(plans)

    st.session_state.weather_data = weather_data
    st.session_state.weather_summary = weather_summary
    st.session_state.display_name = display_name
    st.session_state.plans = plans
    st.session_state.images = generated_images
    st.session_state.refresh_count = refresh_count

    st.session_state.last_options = {
        "city_name": city_name,
        "period": period,
        "styles": styles,
        "gender": gender,
        "fit_preference": fit_preference,
        "custom_request": custom_request,
        "model_name": model_name,
        "image_count": image_count,
    }


def show_generated_images(images):
    title_col, button_col = st.columns([4, 1])

    with title_col:
        st.markdown("## 👑 오늘의 코디")

    with button_col:
        refresh_clicked = st.button("다른 추천 받기", use_container_width=True)

    if not images:
        st.info("아직 생성된 이미지가 없습니다.")
        return refresh_clicked

    cols = st.columns(5)

    for idx, item in enumerate(images):
        col = cols[idx % 5]

        with col:
            if item.get("image_bytes"):
                st.image(item["image_bytes"], use_container_width=True)
            else:
                st.warning("이미지 없음")

            st.markdown(f"**{item.get('title', f'코디 {idx+1}')}**")
            st.caption(item.get("summary", ""))

    return refresh_clicked


def main():
    init_page()
    init_session_state()

    with st.sidebar:
        st.header("설정")

        model_name = st.selectbox(
            "GPT 모델 선택",
            ["gpt-5.4-mini", "gpt-5.5"],
            index=0
        )

        image_count = st.slider(
            "생성할 이미지 수",
            min_value=4,
            max_value=10,
            value=10,
            step=1
        )

        st.caption("이미지는 저용량 설정으로 자동 생성됩니다.")

    st.markdown("## 1. 조건 입력")

    with st.form("condition_form", clear_on_submit=False):
        city_name = st.text_input(
            "지역을 입력하세요",
            value="서울",
            placeholder="예: 서울, 부산, 제주"
        )

        period = st.radio(
            "기간 선택",
            ["이번 주", "이번 달"],
            horizontal=True
        )

        styles = st.multiselect(
            "원하는 스타일을 선택하세요",
            [
                "출근룩",
                "오피스룩",
                "아메카지룩",
                "페미닌",
                "미니멀",
                "캐주얼",
                "스트릿",
                "꾸안꾸",
                "데이트룩",
                "스포티",
                "하객룩",
                "러블리",
                "모던시크",
                "빈티지",
                "프렌치시크",
                "캠퍼스룩"
            ]
        )

        gender = st.selectbox(
            "성별",
            ["상관없음", "여성", "남성"]
        )

        fit_preference = st.selectbox(
            "핏 선호",
            [
                "상관없음",
                "오버핏 선호",
                "슬림핏 선호",
                "편안한 핏 선호",
                "격식 있는 핏 선호",
                "활동적인 핏 선호"
            ]
        )

        custom_request = st.text_input(
            "추가 요청사항",
            placeholder="예: 치마 말고 바지 위주, 너무 튀지 않게, 가방 꼭 포함"
        )

        submitted = st.form_submit_button("코디 이미지 만들기 ✨", use_container_width=True)

    if submitted:
        try:
            run_generation(
                city_name=city_name,
                period=period,
                styles=styles,
                gender=gender,
                fit_preference=fit_preference,
                custom_request=custom_request,
                model_name=model_name,
                image_count=image_count,
                refresh_hint="first generation, modern Korean Pinterest outfit board mood",
                refresh_count=0,
                reuse_weather=False
            )
        except Exception as e:
            st.error("오류가 발생했습니다.")
            st.exception(e)

    if st.session_state.weather_data:
        st.success(f"선택 지역: {st.session_state.display_name}")

        st.markdown("## 🌦️ 일별 날씨")
        with st.expander("일별 날씨 표 보기", expanded=False):
            show_weather_table(st.session_state.weather_data)

    if st.session_state.images:
        refresh_clicked = show_generated_images(st.session_state.images)

        if refresh_clicked:
            try:
                st.session_state.refresh_count += 1
                options = st.session_state.last_options
                refresh_hint = get_refresh_hint(st.session_state.refresh_count)

                run_generation(
                    city_name=options["city_name"],
                    period=options["period"],
                    styles=options["styles"],
                    gender=options["gender"],
                    fit_preference=options["fit_preference"],
                    custom_request=options["custom_request"],
                    model_name=options["model_name"],
                    image_count=options["image_count"],
                    refresh_hint=refresh_hint,
                    refresh_count=st.session_state.refresh_count,
                    reuse_weather=True
                )

                st.rerun()

            except Exception as e:
                st.error("다른 추천을 생성하는 중 오류가 발생했습니다.")
                st.exception(e)


if __name__ == "__main__":
    main()

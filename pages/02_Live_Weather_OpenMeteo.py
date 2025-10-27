import time

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(page_title="Live Weather (Open-Meteo)", page_icon="🌡️", layout="wide")
st.markdown(
    """
    <style>
      [data-testid="stPlotlyChart"], .stPlotlyChart, .stElementContainer {
        transition: none !important;
        opacity: 1 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🌡️ Live Weather — Open-Meteo (Denver)")
st.caption("Current weather via Open-Meteo. Cached fetch, short history in session, auto-refresh timer.")

LAT, LON = 39.7392, -104.9903  # Denver
HEADERS = {"User-Agent": "msudenver-dataviz-class/1.0", "Accept": "application/json"}


def build_url(lat: float, lon: float) -> str:
    return (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&current=temperature_2m,wind_speed_10m"
    )


API_URL = build_url(LAT, LON)

SAMPLE_WX = pd.DataFrame(
    [
        {
            "time": pd.to_datetime("2025-01-01T00:00:00Z", utc=True),
            "temperature": 18.0,  # °C
            "wind": 3.2,  # m/s
        }
    ]
)


@st.cache_data(ttl=600, show_spinner=False)
def fetch_weather(url: str):
    """Return (df, error_message). Never raise. Single 'current' observation."""
    try:
        r = requests.get(url, timeout=10, headers=HEADERS)
        if r.status_code == 429:
            retry_after = r.headers.get("Retry-After", "a bit")
            return None, f"429 Too Many Requests — try again after {retry_after}s"
        r.raise_for_status()
        j = r.json().get("current", {})
        # Defensive parsing; Open-Meteo returns ISO8601 in UTC
        row = {
            "time": pd.to_datetime(j.get("time"), utc=True, errors="coerce"),
            "temperature": j.get("temperature_2m", None),
            "wind": j.get("wind_speed_10m", None),
        }
        df = pd.DataFrame([row]).dropna(subset=["time"])
        return df, None
    except requests.RequestException as e:
        return None, f"Network/HTTP error: {e}"

st.subheader("🔁 Auto Refresh")
c1, c2, c3 = st.columns([1, 1, 2])
with c1:
    refresh_sec = st.slider("Refresh every (sec)", 10, 120, 30)
with c2:
    auto_refresh = st.toggle("Enable auto-refresh", value=False)
with c3:
    st.caption(f"Last refreshed at: {time.strftime('%H:%M:%S')}")

c4, c5 = st.columns([1, 1])
with c4:
    window_min = st.slider("History window (minutes)", 15, 240, 60)
with c5:
    max_points = st.slider("Max points kept", 30, 600, 240)

df_now, err = fetch_weather(API_URL)
if err or df_now is None or df_now.empty:
    st.warning(f"{err or 'No data'}\nShowing sample data so the demo continues.")
    df_now = SAMPLE_WX.copy()

if "wx_hist" not in st.session_state:
    st.session_state.wx_hist = pd.DataFrame(columns=["time", "temperature", "wind"])

hist = pd.concat([st.session_state.wx_hist, df_now], ignore_index=True)
hist = hist.drop_duplicates(subset=["time"]).sort_values("time")

now_utc = pd.Timestamp.now(tz="UTC")
cutoff = now_utc - pd.Timedelta(minutes=window_min)
hist = hist[hist["time"] >= cutoff].tail(max_points).reset_index(drop=True)

st.session_state.wx_hist = hist

st.subheader("📈 Current Metrics")
latest = hist.iloc[-1]
if len(hist) > 1:
    prev = hist.iloc[-2]
    temp_delta = (
        round(latest["temperature"] - prev["temperature"], 2)
        if pd.notna(prev["temperature"])
        else None
    )
    wind_delta = (
        round(latest["wind"] - prev["wind"], 2) if pd.notna(prev["wind"]) else None
    )
else:
    temp_delta, wind_delta = None, None

m1, m2, m3 = st.columns(3)
with m1:
    st.metric(
        "Temperature (°C)",
        value=round(latest["temperature"], 2) if pd.notna(latest["temperature"]) else "—",
        delta=(f"{temp_delta:+} °C" if temp_delta is not None else None),
    )
with m2:
    st.metric(
        "Wind (m/s)",
        value=round(latest["wind"], 2) if pd.notna(latest["wind"]) else "—",
        delta=(f"{wind_delta:+} m/s" if wind_delta is not None else None),
    )
with m3:
    st.write("Latest sample time (UTC):")
    st.code(str(latest["time"]))

st.subheader("🕒 Temperature over time")
if hist["time"].nunique() > 1:
    fig_t = px.line(
        hist,
        x="time",
        y="temperature",
        markers=True,
        title="Temperature (°C) over time",
        labels={"time": "Time (UTC)", "temperature": "°C"},
    )
else:
    fig_t = px.scatter(
        hist,
        x="time",
        y="temperature",
        title="Temperature (°C) — latest",
        labels={"time": "Time (UTC)", "temperature": "°C"},
    )
st.plotly_chart(fig_t, width="stretch")

st.subheader("🌬️ Wind over time")
if hist["time"].nunique() > 1:
    fig_w = px.line(
        hist,
        x="time",
        y="wind",
        markers=True,
        title="Wind speed (m/s) over time",
        labels={"time": "Time (UTC)", "wind": "m/s"},
    )
else:
    fig_w = px.scatter(
        hist,
        x="time",
        y="wind",
        title="Wind speed (m/s) — latest",
        labels={"time": "Time (UTC)", "wind": "m/s"},
    )
st.plotly_chart(fig_w, width="stretch")

with st.expander("Show raw history table"):
    st.dataframe(hist, width="stretch")

if auto_refresh:
    time.sleep(refresh_sec)
    fetch_weather.clear()
    st.rerun()

import time
from typing import Optional, Tuple

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(page_title="Live API Demo (CoinGecko)", page_icon="📡", layout="wide")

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

st.title("📡 Simple Live Data Demo (CoinGecko)")
st.caption("Friendly demo with manual refresh, cached fetch, history window, and fallback data.")

COINS = ["bitcoin", "ethereum"]
VS = "usd"
HEADERS = {"User-Agent": "msudenver-dataviz-class/1.0", "Accept": "application/json"}


def build_url(ids) -> str:
    return f"https://api.coingecko.com/api/v3/simple/price?ids={','.join(ids)}&vs_currencies={VS}"


API_URL = build_url(COINS)

SAMPLE_DF = pd.DataFrame(
    [{"coin": "bitcoin", VS: 68000.0}, {"coin": "ethereum", VS: 3500.0}]
)

@st.cache_data(ttl=300, show_spinner=False)  # Cache for 5 minutes
def fetch_prices(url: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Return (df, error_message). Never raise. Safe for beginners."""
    try:
        resp = requests.get(url, timeout=10, headers=HEADERS)
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After", "a bit")
            return None, f"429 Too Many Requests — try again after {retry_after}s"
        resp.raise_for_status()
        data = resp.json()
        df = (
            pd.DataFrame(data)
            .T.reset_index()
            .rename(columns={"index": "coin", VS: f"{VS}"})
        )
        return df, None
    except requests.RequestException as e:
        return None, f"Network/HTTP error: {e}"

st.subheader("🔁 Auto Refresh Settings")
cols = st.columns(3)
with cols[0]:
    refresh_sec = st.slider("Refresh every (sec)", 10, 120, 30)
with cols[1]:
    auto_refresh = st.toggle("Enable auto-refresh", value=False)
with cols[2]:
    st.caption(f"Last refreshed at: {time.strftime('%H:%M:%S')}")

cols_hist = st.columns(2)
with cols_hist[0]:
    window_minutes = st.slider("History window (minutes)", 15, 180, 60)
with cols_hist[1]:
    max_points = st.slider("Max history points", 30, 600, 200)

df_now, err = fetch_prices(API_URL)
if err or df_now is None or df_now.empty:
    st.warning(f"{err or 'No data from API'}\nShowing sample data so the demo continues.")
    df_now = SAMPLE_DF.copy()

st.subheader("Latest Prices")
st.dataframe(df_now, width="stretch")

bar_fig = px.bar(df_now, x="coin", y=VS, title=f"Current price ({VS.upper()})")
st.plotly_chart(bar_fig, width="stretch")

now_utc = pd.Timestamp.now(tz="UTC")
df_now = df_now.assign(time=now_utc)

if "coin_hist" not in st.session_state:
    st.session_state.coin_hist = pd.DataFrame(columns=["coin", VS, "time"])

hist = pd.concat([st.session_state.coin_hist, df_now], ignore_index=True)
hist = hist.drop_duplicates(subset=["coin", "time"]).sort_values("time")

cutoff = now_utc - pd.Timedelta(minutes=window_minutes)
hist = hist[hist["time"] >= cutoff].tail(max_points).reset_index(drop=True)
st.session_state.coin_hist = hist

st.subheader("📈 History & Metrics")

latest_points = (
    hist.sort_values("time")
    .groupby("coin")
    .tail(1)
    .set_index("coin")
)

metric_cols = st.columns(len(latest_points))
for (coin, row), col in zip(latest_points.iterrows(), metric_cols):
    coin_hist = hist[hist["coin"] == coin].sort_values("time")
    if len(coin_hist) > 1:
        delta = coin_hist.iloc[-1][VS] - coin_hist.iloc[-2][VS]
    else:
        delta = None
    with col:
        st.metric(
            label=f"{coin.title()} ({VS.upper()})",
            value=f"{row[VS]:,.2f}",
            delta=(f"{delta:+,.2f}" if delta is not None else None),
        )

hist_fig = px.line(
    hist,
    x="time",
    y=VS,
    color="coin",
    markers=True,
    labels={"time": "Timestamp (UTC)", VS: f"Price ({VS.upper()})"},
    title="Price history (session window)",
)
st.plotly_chart(hist_fig, width="stretch")

with st.expander("Show raw history"):
    st.dataframe(hist, width="stretch")

if auto_refresh:
    time.sleep(refresh_sec)
    fetch_prices.clear()
    st.rerun()

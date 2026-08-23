import streamlit as st
import pandas as pd
import requests
from io import BytesIO
from datetime import datetime

st.set_page_config(page_title="FRED Veri Robotu", layout="wide")
st.title("📊 FRED Veri Robotu")

DEFAULT_API_KEY = "4a3872cb9838f78df5a9499b4398088b"
BASE = "https://api.stlouisfed.org/fred"

with st.sidebar:
    st.header("⚙️ Settings")
    override_key = st.text_input("API Key (optional)", type="password", placeholder="Enter if you get errors")
    st.caption("FRED Federal Reserve Economic Data")

API_KEY = override_key.strip() if override_key.strip() else DEFAULT_API_KEY

# --- API Helpers ---
def fred_get(endpoint, params):
    params["api_key"] = API_KEY
    params["file_type"] = "json"
    r = requests.get(f"{BASE}/{endpoint}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()

@st.cache_data(show_spinner="Loading categories...")
def get_children(category_id):
    data = fred_get("category/children", {"category_id": category_id})
    return data.get("categories", [])

@st.cache_data(show_spinner="Loading series...")
def get_series_in_category(category_id, limit=1000):
    data = fred_get("category/series", {"category_id": category_id, "limit": limit, "order_by": "popularity", "sort_order": "desc"})
    return data.get("seriess", [])

@st.cache_data(show_spinner="Searching...")
def search_series(query, limit=50):
    data = fred_get("series/search", {"search_text": query, "limit": limit, "order_by": "popularity", "sort_order": "desc"})
    return data.get("seriess", [])

@st.cache_data(show_spinner="Loading observations...")
def get_observations(series_id, start, end):
    data = fred_get("series/observations", {
        "series_id": series_id,
        "observation_start": start,
        "observation_end": end
    })
    return data.get("observations", [])

@st.cache_data(show_spinner="Loading series info...")
def get_series_info(series_id):
    data = fred_get("series", {"series_id": series_id})
    seriess = data.get("seriess", [])
    return seriess[0] if seriess else {}

# --- Top-level categories (root = 0) ---
try:
    top_cats = get_children(0)
except Exception as e:
    st.error(f"Failed to load categories: {e}")
    st.warning("Check your API key in the sidebar. Get one at: https://fred.stlouisfed.org")
    st.stop()

# --- Layout ---
col1, col2 = st.columns([2, 1])

with col1:
    # Search bar
    search_query = st.text_input("🔍  İngilizce yazınız (anahtar kelime)", placeholder="e.g. inflation, unemployment, GDP Turkey, interest, debt..vb")

    if search_query.strip():
        # Search mode
        try:
            results = search_series(search_query.strip())
            if results:
                search_options = ["— Select —"] + [f"{s['title']}  [{s['id']}]" for s in results]
                search_map = {f"{s['title']}  [{s['id']}]": s["id"] for s in results}
                selected_search = st.selectbox("Search Results", search_options)
                active_ticker = search_map.get(selected_search) if selected_search != "— Select —" else None
                active_name   = selected_search.split("  [")[0] if selected_search != "— Select —" else None
            else:
                st.warning("No results found.")
                active_ticker = None
                active_name   = None
        except Exception as e:
            st.error(f"Search error: {e}")
            active_ticker = None
            active_name   = None
    else:
        # Category drill-down mode
        cat1_options = ["— Select —"] + [f"{c['name']}  [{c['id']}]" for c in top_cats]
        cat1_map     = {f"{c['name']}  [{c['id']}]": c["id"] for c in top_cats}
        selected_cat1 = st.selectbox("1️⃣ Category", cat1_options)

        cat2_options = []
        cat2_map     = {}
        selected_cat2 = None

        if selected_cat1 != "— Select —":
            cat1_id = cat1_map[selected_cat1]
            try:
                sub_cats = get_children(cat1_id)
                if sub_cats:
                    cat2_options = ["— Select —"] + [f"{c['name']}  [{c['id']}]" for c in sub_cats]
                    cat2_map     = {f"{c['name']}  [{c['id']}]": c["id"] for c in sub_cats}
                else:
                    cat2_options = ["(no subcategories)"]
            except Exception as e:
                st.warning(f"Could not load subcategories: {e}")

        selected_cat2 = st.selectbox(
            "2️⃣ Subcategory",
            cat2_options if cat2_options else ["— Select category first —"]
        )

        cat3_options = []
        cat3_map     = {}
        selected_cat3 = None

        if selected_cat2 and selected_cat2 not in ("— Select —", "— Select category first —", "(no subcategories)"):
            cat2_id = cat2_map.get(selected_cat2)
            if cat2_id:
                try:
                    sub_sub = get_children(cat2_id)
                    if sub_sub:
                        cat3_options = ["— Select —"] + [f"{c['name']}  [{c['id']}]" for c in sub_sub]
                        cat3_map     = {f"{c['name']}  [{c['id']}]": c["id"] for c in sub_sub}
                    else:
                        cat3_options = ["(no subcategories — select series below)"]
                except Exception as e:
                    st.warning(f"Could not load: {e}")

        if cat3_options and cat3_options[0] != "(no subcategories — select series below)":
            selected_cat3 = st.selectbox(
                "3️⃣ Sub-subcategory",
                cat3_options if cat3_options else ["— Select subcategory first —"]
            )
        else:
            selected_cat3 = selected_cat2  # fall through to series

        # Determine which category to list series from
        final_cat_id = None
        if selected_cat3 and selected_cat3 not in ("— Select —", "— Select subcategory first —", "(no subcategories — select series below)"):
            final_cat_id = cat3_map.get(selected_cat3) if cat3_map else cat2_map.get(selected_cat2)
        elif selected_cat2 and selected_cat2 not in ("— Select —", "— Select category first —", "(no subcategories)"):
            if not cat3_options or cat3_options[0] == "(no subcategories — select series below)":
                final_cat_id = cat2_map.get(selected_cat2)

        series_options = []
        series_map     = {}

        if final_cat_id:
            try:
                series_list = get_series_in_category(final_cat_id)
                if series_list:
                    for s in series_list:
                        label = f"{s['title']}  [{s['id']}]"
                        series_map[label] = s["id"]
                    series_options = ["— Select —"] + list(series_map.keys())
                else:
                    series_options = ["(no series in this category)"]
            except Exception as e:
                st.warning(f"Could not load series: {e}")

        selected_series = st.selectbox(
            "4️⃣ Select Series",
            series_options if series_options else ["— Select a category first —"]
        )

        manual_code = st.text_input("or Enter Series ID Manually", placeholder="e.g. WUITUR, UNRATE, CPIAUCSL")

        if manual_code.strip():
            active_ticker = manual_code.strip().upper()
            active_name   = active_ticker
        elif selected_series and selected_series not in ("— Select —", "— Select a category first —", "(no series in this category)"):
            active_ticker = series_map.get(selected_series)
            active_name   = selected_series.split("  [")[0]
        else:
            active_ticker = None
            active_name   = None

with col2:
    st.markdown("**Date Range**")
    start_date = st.date_input("Start", value=datetime(2010, 1, 1))
    end_date   = st.date_input("End",   value=datetime.today())

# --- Data Fetch ---
if active_ticker:
    try:
        info = get_series_info(active_ticker)
        obs  = get_observations(active_ticker, start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))

        if obs:
            df = pd.DataFrame(obs)
            df["date"]  = pd.to_datetime(df["date"])
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            df = df[["date", "value"]].dropna().sort_values("date")

            st.markdown("---")
            st.subheader(f"📌 {info.get('title', active_name)}")

            freq   = info.get("frequency_short", "—")
            units  = info.get("units_short", info.get("units", "—"))
            src    = info.get("source", "—") if "source" in info else "Federal Reserve"
            season = info.get("seasonal_adjustment_short", "—")

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Series ID",       active_ticker)
            m2.metric("First Date",      df["date"].min().strftime("%Y-%m-%d"))
            m3.metric("Last Date",       df["date"].max().strftime("%Y-%m-%d"))
            m4.metric("Observations",    len(df))

            i1, i2, i3 = st.columns(3)
            i1.metric("Frequency",  freq)
            i2.metric("Units",      units)
            i3.metric("Seasonality", season)

            if info.get("notes"):
                with st.expander("ℹ️ Series Notes"):
                    st.write(info["notes"])

            st.line_chart(df.set_index("date")["value"])

            with st.expander("📋 Data Preview"):
                st.dataframe(df, use_container_width=True)

            output = BytesIO()
            with pd.ExcelWriter(output, engine="openpyxl") as writer:
                df.to_excel(writer, index=False, sheet_name=active_ticker[:30])
            output.seek(0)

            st.download_button(
                label="⬇️ Download as Excel",
                data=output,
                file_name=f"{active_ticker}_{start_date}_{end_date}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            st.warning("No data found for this date range.")

    except Exception as e:
        err_msg = str(e).lower()
        if any(x in err_msg for x in ["400", "401", "403", "bad request", "api key"]):
            st.error("❌ Invalid API key or bad request.")
            st.warning("Enter a valid API key in the sidebar. Get one at: https://fred.stlouisfed.org")
        else:
            st.error(f"Error: {e}")
else:
    st.info("Search for a series or browse by category. You can also enter a Series ID manually.")

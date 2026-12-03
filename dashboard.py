from pathlib import Path
import pandas as pd
import streamlit as st

EXCEL_PATH = Path("reorder_report.xlsx")

st.set_page_config(page_title="StockPulse Reorder Dashboard", layout="wide")
st.title("StockPulse — Inventory Reorder & Review Dashboard")

if not EXCEL_PATH.exists():
    st.error(f"Could not find `{EXCEL_PATH}`. Run `python reorder.py` first to generate it.")
    st.stop()


@st.cache_data
def load_sheets(path: Path) -> dict[str, pd.DataFrame]:
    excel_file = pd.ExcelFile(path)
    return {name: pd.read_excel(excel_file, sheet_name=name) for name in excel_file.sheet_names}


sheets = load_sheets(EXCEL_PATH)
base_df = sheets.get("All_SKUs", next(iter(sheets.values()))).copy()

# Sidebar filters
st.sidebar.header("Filters")

sheet_choice = st.sidebar.selectbox(
    "Source Sheet",
    options=["Filtered View (All_SKUs)"] + list(sheets.keys()),
    index=0,
)

if sheet_choice == "Filtered View (All_SKUs)":
    source_df = base_df.copy()
else:
    source_df = sheets[sheet_choice].copy()

available_actions = sorted(source_df["action"].dropna().unique().tolist()) if "action" in source_df.columns else []
default_actions = [a for a in ["AUTO_DRAFT_PO", "HUMAN_REVIEW"] if a in available_actions] or available_actions

selected_actions = st.sidebar.multiselect(
    "Action Queue",
    options=available_actions,
    default=default_actions,
)

categories = sorted(source_df["Category"].dropna().unique().tolist()) if "Category" in source_df.columns else []
selected_categories = st.sidebar.multiselect(
    "Category",
    options=categories,
    default=categories,
)

sku_query = st.sidebar.text_input("Search SKU", placeholder="e.g. S001_P0003")

max_days = float(source_df["days_left"].max()) if "days_left" in source_df.columns and not source_df.empty else 10.0
max_days_filter = st.sidebar.slider(
    "Max Days Left",
    min_value=0.0,
    max_value=max(1.0, round(max_days + 0.5, 1)),
    value=max(1.0, round(max_days + 0.5, 1)),
    step=0.1,
)

# Apply filters
filtered = source_df.copy()
if selected_actions and "action" in filtered.columns:
    filtered = filtered[filtered["action"].isin(selected_actions)]
if selected_categories and "Category" in filtered.columns:
    filtered = filtered[filtered["Category"].isin(selected_categories)]
if sku_query.strip() and "sku" in filtered.columns:
    filtered = filtered[filtered["sku"].astype(str).str.contains(sku_query.strip(), case=False, na=False)]
if "days_left" in filtered.columns:
    filtered = filtered[filtered["days_left"] <= max_days_filter]

if "days_left" in filtered.columns:
    filtered = filtered.sort_values("days_left", ascending=True).reset_index(drop=True)

# Top summary metrics
auto_count = int((base_df["action"] == "AUTO_DRAFT_PO").sum()) if "action" in base_df.columns else 0
review_count = int((base_df["action"] == "HUMAN_REVIEW").sum()) if "action" in base_df.columns else 0
no_action_count = int((base_df["action"] == "NO_ACTION").sum()) if "action" in base_df.columns else 0
total_order_units = int(filtered["order_qty"].sum()) if "order_qty" in filtered.columns else 0

col1, col2, col3, col4 = st.columns(4)
col1.metric("AUTO_DRAFT_PO (All)", auto_count)
col2.metric("HUMAN_REVIEW (All)", review_count)
col3.metric("NO_ACTION (All)", no_action_count)
col4.metric("Filtered Order Qty", f"{total_order_units:,}")

st.subheader(f"Matching SKUs ({len(filtered)} rows)")
st.dataframe(filtered, use_container_width=True, hide_index=True)

st.download_button(
    label="Download Filtered Rows as CSV",
    data=filtered.to_csv(index=False).encode("utf-8"),
    file_name="filtered_reorder_queue.csv",
    mime="text/csv",
)
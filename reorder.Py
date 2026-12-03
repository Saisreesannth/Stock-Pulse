from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

CSV_PATH = Path("retail_store_inventory.csv")
REPORT_CSV_PATH = Path("reorder_report.csv")
REPORT_XLSX_PATH = Path("reorder_report.xlsx")
LEAD_DAYS = 3
SAFETY_STOCK = 50


def decide_action(prob: float) -> str:
    if prob >= 0.65:
        return "AUTO_DRAFT_PO"
    if prob <= 0.35:
        return "NO_ACTION"
    return "HUMAN_REVIEW"


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    df["Date"] = pd.to_datetime(df["Date"])
    df["sku"] = df["Store ID"].astype(str) + "_" + df["Product ID"].astype(str)
    df = df.sort_values(["sku", "Date"]).reset_index(drop=True)

    # Non-leaky rolling features
    g = df.groupby("sku", group_keys=False)
    df["avg_7d"] = g["Units Sold"].transform(lambda s: s.rolling(7, min_periods=1).mean())
    df["avg_30d"] = g["Units Sold"].transform(lambda s: s.rolling(30, min_periods=1).mean())
    df["days_left"] = df["Inventory Level"] / df["avg_7d"].clip(lower=0.1)

    # Forward reorder label over LEAD_DAYS
    targets = []
    for _, sub in df.groupby("sku", sort=False):
        inv = sub["Inventory Level"].to_numpy()
        sold = sub["Units Sold"].to_numpy()
        y = np.full(len(sub), np.nan)
        for i in range(len(sub) - LEAD_DAYS):
            future_sold = sold[i + 1 : i + 1 + LEAD_DAYS].sum()
            y[i] = 1.0 if (inv[i] - future_sold) <= SAFETY_STOCK else 0.0
        targets.append(pd.Series(y, index=sub.index))

    df["needs_reorder"] = pd.concat(targets).sort_index()
    sup = df.dropna(subset=["needs_reorder"]).assign(needs_reorder=lambda d: d["needs_reorder"].astype(int))

    features = ["Inventory Level", "avg_7d", "avg_30d", "days_left", "Holiday/Promotion", "Discount"]
    split_date = sup["Date"].quantile(0.75)
    train = sup[sup["Date"] <= split_date]
    test = sup[sup["Date"] > split_date].copy()

    # Baseline vs. Logistic Regression
    rule_pred = (test["days_left"] <= LEAD_DAYS).astype(int)
    model = LogisticRegression(max_iter=1000)
    model.fit(train[features], train["needs_reorder"])

    test["prob"] = model.predict_proba(test[features])[:, 1]
    ml_pred = (test["prob"] >= 0.5).astype(int)

    rule_acc = accuracy_score(test["needs_reorder"], rule_pred)
    ml_acc = accuracy_score(test["needs_reorder"], ml_pred)
    ml_prec = precision_score(test["needs_reorder"], ml_pred, zero_division=0)
    ml_rec = recall_score(test["needs_reorder"], ml_pred, zero_division=0)
    ml_f1 = f1_score(test["needs_reorder"], ml_pred, zero_division=0)
    ml_auc = roc_auc_score(test["needs_reorder"], test["prob"])

    print("=" * 68)
    print("STOCKPULSE — MODEL EVALUATION (CHRONOLOGICAL TEST SET)")
    print("=" * 68)
    print(f"Rule Baseline Accuracy : {rule_acc:.3f}")
    print(f"ML Model Accuracy      : {ml_acc:.3f}  (Delta: {ml_acc - rule_acc:+.3f})")
    print(f"ML Precision / Recall  : {ml_prec:.3f} / {ml_rec:.3f}")
    print(f"ML F1 Score / ROC-AUC  : {ml_f1:.3f} / {ml_auc:.3f}")

    # Score latest snapshot for every SKU
    latest_date = df["Date"].max()
    latest = df[df["Date"] == latest_date].copy().sort_values("sku").reset_index(drop=True)
    latest["prob"] = model.predict_proba(latest[features])[:, 1]
    latest["action"] = latest["prob"].apply(decide_action)
    latest["order_qty"] = np.where(
        latest["action"] == "AUTO_DRAFT_PO",
        np.ceil(np.maximum(0.0, latest["avg_7d"] * (LEAD_DAYS + 7) - latest["Inventory Level"])),
        0,
    ).astype(int)

    counts = latest["action"].value_counts().to_dict()
    total_order_units = int(latest["order_qty"].sum())

    print("\n" + "=" * 68)
    print(f"DAILY AUTOMATION SUMMARY ({latest_date.date()}) — {len(latest)} TOTAL SKUs")
    print("=" * 68)
    print(f"  AUTO_DRAFT_PO : {counts.get('AUTO_DRAFT_PO', 0):3d} SKUs")
    print(f"  HUMAN_REVIEW  : {counts.get('HUMAN_REVIEW', 0):3d} SKUs")
    print(f"  NO_ACTION     : {counts.get('NO_ACTION', 0):3d} SKUs")
    print(f"  Total Draft Order Qty : {total_order_units:,} units")

    display_df = latest[["sku", "Category", "Inventory Level", "avg_7d", "days_left", "prob", "action", "order_qty"]].copy()
    display_df["avg_7d"] = display_df["avg_7d"].round(1)
    display_df["days_left"] = display_df["days_left"].round(1)
    display_df["prob"] = display_df["prob"].round(2)

    print("\n--- Priority Auto-Draft Orders (Top 15 by Lowest Days Left) ---")
    top_orders = (
        display_df[display_df["action"] == "AUTO_DRAFT_PO"]
        .sort_values("days_left")
        .head(15)
    )
    print(top_orders.to_string(index=False))

    review_df = display_df[display_df["action"] == "HUMAN_REVIEW"]
    if not review_df.empty:
        print(f"\n--- Human Review Queue ({len(review_df)} SKUs) ---")
        print(review_df.head(10).to_string(index=False))

    # Save CSV and formatted Excel workbook
    latest.to_csv(REPORT_CSV_PATH, index=False)

    sheets = {
        "All_SKUs": display_df,
        "Auto_Draft_PO": display_df[display_df["action"] == "AUTO_DRAFT_PO"].sort_values("days_left"),
        "Human_Review": display_df[display_df["action"] == "HUMAN_REVIEW"].sort_values("prob"),
        "No_Action": display_df[display_df["action"] == "NO_ACTION"],
    }

    with pd.ExcelWriter(REPORT_XLSX_PATH, engine="openpyxl") as writer:
        for sheet_name, sheet_df in sheets.items():
            sheet_df.to_excel(writer, sheet_name=sheet_name, index=False)
            ws = writer.sheets[sheet_name]

            header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)
            for col_idx in range(1, len(sheet_df.columns) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font

            for col_idx, col in enumerate(sheet_df.columns, start=1):
                max_len = max(
                    len(str(col)),
                    *(len(str(val)) for val in sheet_df[col].head(200)),
                )
                ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 32)

    print(f"\nSaved CSV report to   : {REPORT_CSV_PATH.resolve()}")
    print(f"Saved Excel report to : {REPORT_XLSX_PATH.resolve()}")


if __name__ == "__main__":
    main()
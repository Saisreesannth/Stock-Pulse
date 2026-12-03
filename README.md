# StockPulse — Automated Low-Stock & Reorder Trigger

StockPulse is a retail inventory reorder engine and interactive review dashboard built with Python, scikit-learn, and Streamlit. Using historical store-product sales and stock levels, it predicts near-term stockout risk over a configurable supplier lead time and routes SKUs into automated or human-in-the-loop queues.

---

## Key Features

* **Leak-Free Feature Engineering:** Computes rolling demand averages (`avg_7d`, `avg_30d`) and estimated stock runway (`days_left`) per store-product SKU (`Store ID_Product ID`) without using future information.
* **Chronological Evaluation:** Trains and evaluates a Logistic Regression classifier on a chronological split against a simple `days_left <= LEAD_DAYS` rule baseline (`0.796` ML accuracy vs. `0.752` rule accuracy, `0.842` precision, `0.912` recall, `0.875` F1, and `0.825` ROC-AUC).
* **Three-Tier Automation Routing:**
  * `AUTO_DRAFT_PO` (`prob >= 0.65`): High-confidence low-stock risk; calculates draft order quantities to cover lead time plus target stock days.
  * `HUMAN_REVIEW` (`0.35 < prob < 0.65`): Uncertain/borderline risk; holds automatic ordering (`order_qty = 0`) for buyer verification.
  * `NO_ACTION` (`prob <= 0.35`): Low near-term risk; no order or review needed.
* **CSV & Multi-Sheet Excel Export:** Generates `reorder_report.csv` and a formatted `reorder_report.xlsx` workbook containing `All_SKUs`, `Auto_Draft_PO`, `Human_Review`, and `No_Action` sheets.
* **Interactive Streamlit Dashboard:** Lets buyers filter SKUs by queue action, category, SKU search, and maximum days left, and export filtered rows to CSV.

---

## Project Structure

```text
Stock Pulse/
├── reorder.py                  # Feature engineering, ML training/evaluation, routing & report export
├── dashboard.py                # Interactive Streamlit dashboard reading reorder_report.xlsx
├── retail_store_inventory.csv  # Input retail store-product daily inventory & sales dataset
├── reorder_report.csv          # Generated full SKU report (CSV)
├── reorder_report.xlsx         # Generated formatted Excel workbook with separate tabs
├── .gitignore                  # Git ignore rules for caches and generated files
└── README.md                   # Project documentation

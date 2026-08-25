"""
Resilience and normalization layer for Monday.com Deals and Work Orders boards.
"""
from __future__ import annotations
from monday_api import get_board_items, get_secret
import os
from datetime import datetime, timezone
from typing import Any
import pandas as pd
from dotenv import load_dotenv

from monday_api import get_board_items

load_dotenv()

DEAL_VALUE_COL = "Masked Deal value"
PROBABILITY_COL = "Closure Probability"
WEIGHTED_VALUE_COL = "Weighted Value"

DEAL_DATE_COLS = ["Close Date (A)", "Tentative Close Date", "Created Date"]
DEAL_TEXT_COLS = ["Sector/service", "Deal Stage"]

WO_NUMERIC_COLS = [
    "Amount in Rupees (Excl of GST) (Masked)",
    "Amount in Rupees (Incl of GST) (Masked)",
    "Billed Value in Rupees (Excl of GST.) (Masked)",
    "Billed Value in Rupees (Incl of GST.) (Masked)",
    "Collected Amount in Rupees (Incl of GST.) (Masked)",
    "Amount Receivable (Masked)",
    "Amount to be billed in Rs. (Exl. of GST) (Masked)",
    "Amount to be billed in Rs. (Incl. of GST) (Masked)"
]
WO_DATE_COLS = [
    "Probable Start Date",
    "Probable End Date",
    "Data Delivery Date",
    "Date of PO/LOI",
    "Last invoice date",
    "Collection Date"
]
WO_TEXT_COLS = ["Sector", "Execution Status", "Billing Status", "Collection status", "Invoice Status"]

_EMPTY_TOKENS = {
    "", "-", "--", "nan", "none", "null", "n/a", "na", "unassigned", "not assigned", "#n/a"
}

# Standard stage probability fallbacks when field is empty
STAGE_PROBABILITIES = {
    "Won": 1.0,
    "Closed Won": 1.0,
    "Negotiation": 0.7,
    "Proposal": 0.5,
    "Sales Qualified Leads": 0.3,
    "Lead": 0.1,
    "Lost": 0.0,
    "Closed Lost": 0.0
}

def _parse_numeric(series: pd.Series) -> pd.Series:
    if series is None or len(series) == 0:
        return pd.Series(dtype="float64")
    text = (
        series.astype("string")
        .str.replace("₹", "", regex=False)
        .str.replace("$", "", regex=False)
        .str.replace(r"(?i)\brs\.?\b", "", regex=True)
        .str.replace(",", "", regex=False)
        .str.strip()
    )
    return pd.to_numeric(text, errors="coerce").fillna(0.0)

def _parse_probability(series: pd.Series, stage_series: pd.Series = None) -> pd.Series:
    if series is None or len(series) == 0:
        return pd.Series(dtype="float64")
    text = series.astype("string").str.replace("%", "", regex=False).str.strip()
    values = pd.to_numeric(text, errors="coerce")
    
    # Scale if > 1.0
    scaled = values.apply(lambda x: float(x) / 100.0 if pd.notna(x) and float(x) > 1.0 else float(x) if pd.notna(x) else None)
    
    # If missing, fallback to stage mapping or default 0.25
    if stage_series is not None:
        def get_fallback(stage):
            st_clean = str(stage).strip()
            for key, prob in STAGE_PROBABILITIES.items():
                if key.lower() in st_clean.lower():
                    return prob
            return 0.25

        fallbacks = stage_series.apply(get_fallback)
        scaled = scaled.fillna(fallbacks)
    else:
        scaled = scaled.fillna(0.25)

    return scaled.clip(lower=0.0, upper=1.0)

def _normalize_text(series: pd.Series) -> pd.Series:
    if series is None or len(series) == 0:
        return pd.Series(dtype="string")
    cleaned = series.astype("string").str.strip().str.title()
    blank = cleaned.isna() | cleaned.str.lower().isin(_EMPTY_TOKENS)
    return cleaned.mask(blank, "Unassigned")

def clean_deals_data(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Item ID", "Item Name", DEAL_VALUE_COL, PROBABILITY_COL, WEIGHTED_VALUE_COL] + DEAL_DATE_COLS + DEAL_TEXT_COLS)

    out = df.copy()
    out[DEAL_VALUE_COL] = _parse_numeric(out[DEAL_VALUE_COL]) if DEAL_VALUE_COL in out.columns else 0.0

    stage_col = out["Deal Stage"] if "Deal Stage" in out.columns else None
    out[PROBABILITY_COL] = _parse_probability(out[PROBABILITY_COL] if PROBABILITY_COL in out.columns else None, stage_col)
    out[WEIGHTED_VALUE_COL] = (out[DEAL_VALUE_COL] * out[PROBABILITY_COL]).astype(float)

    for col in DEAL_DATE_COLS:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce")
        else:
            out[col] = pd.NaT

    for col in DEAL_TEXT_COLS:
        if col in out.columns:
            out[col] = _normalize_text(out[col])
        else:
            out[col] = "Unassigned"

    return out

def clean_work_orders_data(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Item ID", "Item Name"] + WO_NUMERIC_COLS + WO_DATE_COLS + WO_TEXT_COLS)

    out = df.copy()
    for col in WO_NUMERIC_COLS:
        out[col] = _parse_numeric(out[col]) if col in out.columns else 0.0

    for col in WO_DATE_COLS:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce")
        else:
            out[col] = pd.NaT

    for col in WO_TEXT_COLS:
        if col in out.columns:
            out[col] = _normalize_text(out[col])
        else:
            out[col] = "Unassigned"

    return out

def get_data_health(df_deals: pd.DataFrame, df_wo: pd.DataFrame) -> dict[str, Any]:
    n_deals = int(len(df_deals)) if df_deals is not None else 0
    n_wo = int(len(df_wo)) if df_wo is not None else 0

    missing_deals_val = int((df_deals[DEAL_VALUE_COL] == 0.0).sum()) if (df_deals is not None and DEAL_VALUE_COL in df_deals.columns) else 0
    missing_close = int(df_deals["Close Date (A)"].isna().sum()) if (df_deals is not None and "Close Date (A)" in df_deals.columns) else 0
    unassigned_sec = int((df_deals["Sector/service"] == "Unassigned").sum()) if (df_deals is not None and "Sector/service" in df_deals.columns) else 0
    missing_ar = int((df_wo["Amount Receivable (Masked)"] == 0.0).sum()) if (df_wo is not None and "Amount Receivable (Masked)" in df_wo.columns) else 0

    return {
        "deals_rows": n_deals,
        "wo_rows": n_wo,
        "missing_deal_values": missing_deals_val,
        "missing_deal_values_pct": round((missing_deals_val / n_deals * 100.0), 1) if n_deals > 0 else 0.0,
        "missing_close_dates": missing_close,
        "missing_close_dates_pct": round((missing_close / n_deals * 100.0), 1) if n_deals > 0 else 0.0,
        "unassigned_sectors": unassigned_sec,
        "unassigned_sectors_pct": round((unassigned_sec / n_deals * 100.0), 1) if n_deals > 0 else 0.0,
        "missing_receivables": missing_ar,
        "missing_receivables_pct": round((missing_ar / n_wo * 100.0), 1) if n_wo > 0 else 0.0,
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    }

def load_data() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    deals_id = get_secret("DEALS_BOARD_ID", "5030843351")
    wo_id = get_secret("WORK_ORDERS_BOARD_ID", "5030843727")

    deals_raw = get_board_items(deals_id)
    wo_raw = get_board_items(wo_id)

    deals_df = clean_deals_data(deals_raw)
    wo_df = clean_work_orders_data(wo_raw)
    health = get_data_health(deals_df, wo_df)

    return deals_df, wo_df, health
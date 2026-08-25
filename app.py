"""
Resilience and normalization layer for Monday.com Deals and Work Orders boards.
"""
from __future__ import annotations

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

_EMPTY_TOKENS = {
    "", "-", "--", "nan", "none", "null", "n/a", "na", "unassigned", "not assigned", "#n/a"
}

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

def _find_matching_col(df: pd.DataFrame, keywords: list[str]) -> str | None:
    """Finds the first column in DataFrame matching any of the given keywords."""
    for col in df.columns:
        if any(kw in str(col).lower() for kw in keywords):
            return col
    return None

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
    
    scaled = values.apply(lambda x: float(x) / 100.0 if pd.notna(x) and float(x) > 1.0 else float(x) if pd.notna(x) else None)
    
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
        return pd.DataFrame()

    out = df.copy()

    # Dynamic column resolution
    val_col = _find_matching_col(out, ["masked deal value", "deal value", "val", "amount", "revenue"])
    prob_col = _find_matching_col(out, ["closure probability", "probability", "prob", "confidence"])
    stage_col_name = _find_matching_col(out, ["deal stage", "stage", "status"])
    sector_col_name = _find_matching_col(out, ["sector/service", "sector", "service", "industry", "vertical"])
    close_col_name = _find_matching_col(out, ["close date (a)", "close date", "tentative close date"])

    # 1. Deal Value
    out[DEAL_VALUE_COL] = _parse_numeric(out[val_col]) if val_col else 0.0

    # 2. Stage & Probability
    out["Deal Stage"] = _normalize_text(out[stage_col_name]) if stage_col_name else "Unassigned"
    out[PROBABILITY_COL] = _parse_probability(out[prob_col] if prob_col else None, out["Deal Stage"])
    out[WEIGHTED_VALUE_COL] = (out[DEAL_VALUE_COL] * out[PROBABILITY_COL]).astype(float)

    # 3. Sector
    out["Sector/service"] = _normalize_text(out[sector_col_name]) if sector_col_name else "Unassigned"

    # 4. Close Date
    out["Close Date (A)"] = pd.to_datetime(out[close_col_name], errors="coerce") if close_col_name else pd.NaT

    return out

def clean_work_orders_data(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()

    # Dynamic column resolution for Work Orders
    ar_col = _find_matching_col(out, ["amount receivable", "receivable", "ar", "pending"])
    contract_col = _find_matching_col(out, ["amount in rupees (excl of gst)", "contract value", "amount", "excl"])
    billed_col = _find_matching_col(out, ["billed value", "billed", "invoiced"])
    status_col = _find_matching_col(out, ["execution status", "status", "stage", "progress"])

    out["Amount Receivable (Masked)"] = _parse_numeric(out[ar_col]) if ar_col else 0.0
    out["Amount in Rupees (Excl of GST) (Masked)"] = _parse_numeric(out[contract_col]) if contract_col else 0.0
    out["Billed Value in Rupees (Excl of GST.) (Masked)"] = _parse_numeric(out[billed_col]) if billed_col else 0.0
    out["Execution Status"] = _normalize_text(out[status_col]) if status_col else "Unassigned"

    # Clean remaining numeric columns dynamically
    for col in out.columns:
        if any(k in str(col).lower() for k in ["amount", "billed", "collected", "receivable", "value", "rs"]):
            out[col] = _parse_numeric(out[col])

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
    deals_id = os.getenv("DEALS_BOARD_ID", "5030845167")
    wo_id = os.getenv("WORK_ORDERS_BOARD_ID", "5030845218")

    deals_raw = get_board_items(deals_id)
    wo_raw = get_board_items(wo_id)

    deals_df = clean_deals_data(deals_raw)
    wo_df = clean_work_orders_data(wo_raw)
    health = get_data_health(deals_df, wo_df)

    return deals_df, wo_df, health
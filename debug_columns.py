"""
Diagnostic script: prints the ACTUAL column titles coming back from your
Monday.com boards, and compares them against the column names data_engine.py
expects. Run this locally (where you have network access to api.monday.com):

    python debug_columns.py

This will NOT modify anything - it's read-only, for diagnosis only.
"""
import os
from dotenv import load_dotenv
from monday_api import get_board_items
import data_engine as de

load_dotenv()

deals_id = os.getenv("DEALS_BOARD_ID", "5030843351")
wo_id = os.getenv("WORK_ORDERS_BOARD_ID", "5030843727")

def compare(label, expected_cols, actual_cols):
    print(f"\n=== {label} ===")
    print(f"Actual columns returned by Monday.com ({len(actual_cols)}):")
    for c in actual_cols:
        print(f"   - {repr(c)}")

    print(f"\nColumns data_engine.py is looking for:")
    missing = []
    for c in expected_cols:
        hit = c in actual_cols
        print(f"   {'OK ' if hit else 'MISSING'} {repr(c)}")
        if not hit:
            missing.append(c)

    if missing:
        print(f"\n!! {len(missing)} expected column(s) not found on the board.")
        print("   These are likely near-matches (fix the constant in data_engine.py")
        print("   to match the board exactly, OR rename the column in Monday.com):")
        for m in missing:
            # naive close-match suggestion
            m_norm = m.lower().replace(" ", "").replace("/", "").replace("(", "").replace(")", "")
            for a in actual_cols:
                a_norm = a.lower().replace(" ", "").replace("/", "").replace("(", "").replace(")", "")
                if m_norm == a_norm or m_norm in a_norm or a_norm in m_norm:
                    print(f"     '{m}'  ->  looks like it might be  '{a}'")
    else:
        print("\nAll expected columns found. ✅")


print("Fetching Deals board...")
deals_raw = get_board_items(deals_id)
deals_expected = [de.DEAL_VALUE_COL, de.PROBABILITY_COL] + de.DEAL_DATE_COLS + de.DEAL_TEXT_COLS
compare("DEALS BOARD", deals_expected, list(deals_raw.columns))

print("\nFetching Work Orders board...")
wo_raw = get_board_items(wo_id)
wo_expected = de.WO_NUMERIC_COLS + de.WO_DATE_COLS + de.WO_TEXT_COLS
compare("WORK ORDERS BOARD", wo_expected, list(wo_raw.columns))

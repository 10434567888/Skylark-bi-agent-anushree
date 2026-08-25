import os
import requests
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

MONDAY_API_URL = "https://api.monday.com/v2"

def _get_secret(key_name: str, fallback: str = "") -> str:
    """Helper function to fetch keys from env vars or Streamlit secrets safely."""
    val = os.getenv(key_name)
    if val:
        return val
    try:
        if key_name in st.secrets:
            return str(st.secrets[key_name])
    except Exception:
        pass
    return fallback

def get_board_items(board_id: str, api_key: str = None) -> pd.DataFrame:
    """
    Dynamically fetches all items and column values from a specified Monday.com board.
    """
    token = api_key or _get_secret("MONDAY_API_KEY")
    if not token:
        raise ValueError("MONDAY_API_KEY is not set in environment or arguments.")

    headers = {
        "Authorization": token,
        "API-Version": "2023-10",
        "Content-Type": "application/json"
    }

    # Query board items with column titles and formatted values
    query = """
    query ($boardIds: [ID!]) {
      boards (ids: $boardIds) {
        id
        name
        columns {
          id
          title
          type
        }
        items_page (limit: 500) {
          items {
            id
            name
            column_values {
              column {
                title
              }
              text
              value
            }
          }
        }
      }
    }
    """
    variables = {"boardIds": [str(board_id)]}

    response = requests.post(
        MONDAY_API_URL, 
        json={"query": query, "variables": variables}, 
        headers=headers,
        timeout=20
    )
    
    if response.status_code != 200:
        raise Exception(f"API query failed with status code {response.status_code}: {response.text}")

    payload = response.json()
    if "errors" in payload:
        raise Exception(f"GraphQL Errors: {payload['errors']}")

    boards = payload.get("data", {}).get("boards", [])
    if not boards:
        raise Exception(f"Board with ID {board_id} not found or inaccessible.")

    board_info = boards[0]
    items = board_info.get("items_page", {}).get("items", [])

    rows = []
    for item in items:
        row = {"Item ID": item.get("id"), "Item Name": item.get("name")}
        for col_val in item.get("column_values", []):
            col_title = col_val.get("column", {}).get("title")
            if col_title:
                row[col_title] = col_val.get("text")
        rows.append(row)

    df = pd.DataFrame(rows)
    return df

if __name__ == "__main__":
    deals_id = _get_secret("DEALS_BOARD_ID")
    work_orders_id = _get_secret("WORK_ORDERS_BOARD_ID")
    
    print(f"Fetching Deals Board (ID: {deals_id})...")
    df_deals = get_board_items(deals_id)
    print("--- Deals Columns & Sample ---")
    print("Columns:", list(df_deals.columns))
    print(f"Total Rows: {len(df_deals)}")
    print(df_deals.head(2))

    print(f"\nFetching Work Orders Board (ID: {work_orders_id})...")
    df_wo = get_board_items(work_orders_id)
    print("--- Work Orders Columns & Sample ---")
    print("Columns:", list(df_wo.columns))
    print(f"Total Rows: {len(df_wo)}")
    print(df_wo.head(2))
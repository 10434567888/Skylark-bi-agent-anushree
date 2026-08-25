import os
import requests
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

MONDAY_API_URL = "https://api.monday.com/v2"

def get_secret(key: str, default: str = "") -> str:
    """Fetches key from os.getenv first, then st.secrets as fallback."""
    val = os.getenv(key)
    if val:
        return val
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default

def get_board_items(board_id: str, api_key: str = None) -> pd.DataFrame:
    """
    Dynamically fetches all items and column values from a specified Monday.com board.
    """
    token = api_key or get_secret("MONDAY_API_KEY")
    if not token:
        raise ValueError("MONDAY_API_KEY is not set in environment or arguments.")

    headers = {
        "Authorization": token,
        "API-Version": "2023-10",
        "Content-Type": "application/json"
    }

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

    return pd.DataFrame(rows)
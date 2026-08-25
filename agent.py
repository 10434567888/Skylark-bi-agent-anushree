import os
import pandas as pd
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY", "")
client = OpenAI(api_key=api_key) if api_key and not api_key.startswith("your_") else None

def get_pipeline_by_sector(df_deals: pd.DataFrame) -> str:
    if df_deals is None or df_deals.empty:
        return "No deals data available."
    
    grouped = df_deals.groupby("Sector/service").agg(
        total_deals=("Item ID", "count"),
        total_value=("Masked Deal value", "sum"),
        weighted_val=("Weighted Value", "sum")
    ).reset_index()

    headers = ["Sector / Service", "Total Deals", "Total Pipeline Value", "Weighted Pipeline Value"]
    rows = [
        f"| {' | '.join(headers)} |",
        f"| {' | '.join([':---'] * len(headers))} |"
    ]
    
    for _, row in grouped.iterrows():
        sec = str(row["Sector/service"])
        cnt = str(int(row["total_deals"]))
        val = f"₹{float(row['total_value']):,.2f}"
        w_val = f"₹{float(row['weighted_val']):,.2f}"
        rows.append(f"| {sec} | {cnt} | {val} | {w_val} |")

    return "\n".join(rows)

def get_work_order_risks(df_wo: pd.DataFrame) -> str:
    if df_wo is None or df_wo.empty:
        return "No work order data available."

    total_contract = float(df_wo["Amount in Rupees (Excl of GST) (Masked)"].sum())
    total_billed = float(df_wo["Billed Value in Rupees (Excl of GST.) (Masked)"].sum())
    total_ar = float(df_wo["Amount Receivable (Masked)"].sum())

    status_counts = df_wo["Execution Status"].value_counts()
    status_lines = "\n".join([f"- **{status}**: {int(cnt)} orders" for status, cnt in status_counts.items()])

    return f"""| Metric | Value |
| :--- | :--- |
| **Total Contract Value (Excl GST)** | ₹{total_contract:,.2f} |
| **Total Billed Value** | ₹{total_billed:,.2f} |
| **Total Outstanding Receivables (AR)** | ₹{total_ar:,.2f} |

**Execution Status Distribution:**
{status_lines}
"""

def get_deals_vs_execution_summary(df_deals: pd.DataFrame, df_wo: pd.DataFrame) -> str:
    total_deals_val = float(df_deals["Masked Deal value"].sum()) if df_deals is not None else 0.0
    weighted_deals_val = float(df_deals["Weighted Value"].sum()) if df_deals is not None else 0.0
    total_contract_val = float(df_wo["Amount in Rupees (Excl of GST) (Masked)"].sum()) if df_wo is not None else 0.0
    total_billed_val = float(df_wo["Billed Value in Rupees (Excl of GST.) (Masked)"].sum()) if df_wo is not None else 0.0
    total_ar = float(df_wo["Amount Receivable (Masked)"].sum()) if df_wo is not None else 0.0

    return f"""### 🔄 Commercial Pipeline vs Operational Execution

| Category | Value | Description |
| :--- | :--- | :--- |
| **Total Deals Pipeline** | ₹{total_deals_val:,.2f} | Gross potential value across all active leads/stages |
| **Weighted Pipeline** | ₹{weighted_deals_val:,.2f} | Expected value adjusted for stage probability |
| **Contracted POs (WO)** | ₹{total_contract_val:,.2f} | Total contracted value committed by customers |
| **Executed & Billed** | ₹{total_billed_val:,.2f} | Revenue recognized from completed project milestones |
| **Outstanding Receivables** | ₹{total_ar:,.2f} | Invoiced amounts pending payment collection |

**Key Observations:**
* **Conversion Rate:** Work order execution covers **{((total_contract_val / total_deals_val) * 100) if total_deals_val > 0 else 0:.1f}%** of total gross pipeline value.
* **Billing Efficiency:** **{((total_billed_val / total_contract_val) * 100) if total_contract_val > 0 else 0:.1f}%** of contracted PO value has been successfully billed.
"""

def generate_leadership_briefing(df_deals: pd.DataFrame, df_wo: pd.DataFrame, health: dict) -> str:
    total_deals = int(len(df_deals)) if df_deals is not None else 0
    pipeline_val = float(df_deals["Masked Deal value"].sum()) if (df_deals is not None and not df_deals.empty) else 0.0
    weighted_val = float(df_deals["Weighted Value"].sum()) if (df_deals is not None and not df_deals.empty) else 0.0

    total_wo = int(len(df_wo)) if df_wo is not None else 0
    total_po_val = float(df_wo["Amount in Rupees (Excl of GST) (Masked)"].sum()) if (df_wo is not None and not df_wo.empty) else 0.0
    total_billed = float(df_wo["Billed Value in Rupees (Excl of GST.) (Masked)"].sum()) if (df_wo is not None and not df_wo.empty) else 0.0
    total_ar = float(df_wo["Amount Receivable (Masked)"].sum()) if (df_wo is not None and not df_wo.empty) else 0.0

    return f"""### 📊 Executive Leadership Briefing

**1. Commercial Pipeline Overview**
* **Total Deals in Funnel:** {total_deals}
* **Total Pipeline Value:** ₹{pipeline_val:,.2f}
* **Weighted Value (Probability Adjusted):** ₹{weighted_val:,.2f}

**2. Operational & Revenue Execution**
* **Active Work Orders:** {total_wo}
* **Total Contracted PO Value:** ₹{total_po_val:,.2f}
* **Executed & Billed Value:** ₹{total_billed:,.2f}
* **Unbilled Work Order Backlog:** ₹{(total_po_val - total_billed):,.2f}

**3. Financial Risk & Collections**
* **Total Accounts Receivable (AR):** ₹{total_ar:,.2f}

**4. ⚠️ Data Hygiene Caveats**
* **{health.get('missing_deal_values_pct', 0.0)}%** of deals have masked values recorded as zero.
* **{health.get('missing_close_dates_pct', 0.0)}%** of deals lack explicit close dates.
* **{health.get('unassigned_sectors', 0)}** records missing sector categorization.
"""

def ask_bi_agent(user_prompt: str, df_deals: pd.DataFrame, df_wo: pd.DataFrame, health: dict, chat_history: list = None) -> str:
    prompt_lower = user_prompt.lower()
    
    # Handle direct commands deterministically first
    if "compare" in prompt_lower or "execution vs" in prompt_lower or "deals vs" in prompt_lower:
        return get_deals_vs_execution_summary(df_deals, df_wo)
    if "sector" in prompt_lower or "pipeline" in prompt_lower:
        return get_pipeline_by_sector(df_deals)
    if "risk" in prompt_lower or "ar" in prompt_lower or "receivable" in prompt_lower:
        return get_work_order_risks(df_wo)

    # If OpenAI API is available, query LLM
    if client:
        pipeline_table = get_pipeline_by_sector(df_deals)
        wo_summary = get_work_order_risks(df_wo)
        
        system_prompt = f"""You are Skylark Drones' Lead Executive Business Intelligence AI Agent.
Context Data:
--- Deals Summary by Sector ---
{pipeline_table}

--- Work Orders & Operational Summary ---
{wo_summary}

--- Data Hygiene Health ---
Missing close dates: {health.get('missing_close_dates_pct', 0.0)}%
Missing deal values: {health.get('missing_deal_values_pct', 0.0)}%

Instructions:
1. Provide concise, executive answers using Markdown tables and bullet points.
2. If data is missing or incomplete, explicitly state data hygiene caveats.
"""
        messages = [{"role": "system", "content": system_prompt}]
        if chat_history:
            for msg in chat_history[-4:]:
                messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_prompt})

        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.2
            )
            return response.choices[0].message.content
        except Exception:
            # Safe deterministic fallback if quota or network issue occurs
            pass

    # Built-in fallback
    return f"""**Executive Summary for query:** *"{user_prompt}"*

{get_deals_vs_execution_summary(df_deals, df_wo)}

*Data hygiene caveat: {health.get('missing_close_dates_pct', 0.0)}% of deals lack close dates.*"""
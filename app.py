import streamlit as st
import pandas as pd
from data_engine import load_data
from agent import ask_bi_agent, generate_leadership_briefing, get_pipeline_by_sector, get_work_order_risks

st.set_page_config(page_title="Skylark Drones · Executive BI Agent", page_icon="🛸", layout="wide")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "df_deals" not in st.session_state:
    st.session_state.df_deals = None
if "df_wo" not in st.session_state:
    st.session_state.df_wo = None
if "health" not in st.session_state:
    st.session_state.health = None

def refresh_data():
    with st.spinner("Connecting to Monday.com boards via GraphQL..."):
        deals, wo, health = load_data()
        st.session_state.df_deals = deals
        st.session_state.df_wo = wo
        st.session_state.health = health

if st.session_state.df_deals is None:
    refresh_data()

deals = st.session_state.df_deals
wo = st.session_state.df_wo
health = st.session_state.health

with st.sidebar:
    st.title("🛸 Skylark BI Agent")
    st.caption("Dynamic Monday.com Intelligence Hub")
    
    if health:
        st.success(f"Live sync OK · {health.get('synced_at', '')}")
    
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Deals", len(deals) if deals is not None else 0)
    with col2:
        st.metric("Work Orders", len(wo) if wo is not None else 0)
        
    st.markdown("---")
    st.markdown("**Data Completeness**")
    if health:
        st.caption(f"• Missing deal values: {health.get('missing_deal_values', 0)} ({health.get('missing_deal_values_pct', 0.0)}%)")
        st.caption(f"• Missing close dates: {health.get('missing_close_dates', 0)} ({health.get('missing_close_dates_pct', 0.0)}%)")
        st.caption(f"• Unassigned sectors: {health.get('unassigned_sectors', 0)} ({health.get('unassigned_sectors_pct', 0.0)}%)")

    st.markdown("---")
    if st.button("🔄 Refresh Monday.com Data", use_container_width=True):
        refresh_data()
        st.rerun()

    if st.button("📑 Generate Leadership Update", type="primary", use_container_width=True):
        brief = generate_leadership_briefing(deals, wo, health)
        st.session_state.messages.append({"role": "assistant", "content": brief})
        st.rerun()

st.title("Executive BI Agent")
st.caption("Conversational analytics over live Monday.com Deals Pipeline & Work Orders")

qcol1, qcol2, qcol3 = st.columns(3)
if qcol1.button("📊 Pipeline by Sector", use_container_width=True):
    response = get_pipeline_by_sector(deals)
    st.session_state.messages.append({"role": "user", "content": "Summarize the deals pipeline by Sector."})
    st.session_state.messages.append({"role": "assistant", "content": response})
    st.rerun()

if qcol2.button("⚠️ Work Order Delays & AR Risk", use_container_width=True):
    response = get_work_order_risks(wo)
    st.session_state.messages.append({"role": "user", "content": "What is our current Accounts Receivable & Execution status?"})
    st.session_state.messages.append({"role": "assistant", "content": response})
    st.rerun()

if qcol3.button("🔄 Deals vs Execution Overview", use_container_width=True):
    response = ask_bi_agent("Compare total pipeline potential against active executed work orders.", deals, wo, health, st.session_state.messages)
    st.session_state.messages.append({"role": "user", "content": "Compare deals vs execution performance."})
    st.session_state.messages.append({"role": "assistant", "content": response})
    st.rerun()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask about pipeline, execution, billing, or AR..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Analyzing cross-board records..."):
            ans = ask_bi_agent(prompt, deals, wo, health, st.session_state.messages)
            st.markdown(ans)
            st.session_state.messages.append({"role": "assistant", "content": ans})
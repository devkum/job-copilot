"""screens/costs.py: what Claude cost, what caching saved, and the daily limit."""

from datetime import datetime

import pandas as pd
import streamlit as st

import config
from ai.client import costs_since, dollars, spent_today
from db.settings import daily_limit, set_daily_limit

STEP_NAMES = {
    "read_resume": "Reading resumes", "quick_add_questions": "Quick add", "quick_add_facts": "Quick add",
    "review_resume": "Resume review", "improve_wording": "Resume review", "read_job": "Reading job posts",
    "split_posts": "Finding jobs in a paste", "match_job": "Matching jobs"}

st.title("Costs")
st.write("These are the app's own estimates, from the prices in `config.py`. Your bill is in the Claude Console.")

month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
rows = costs_since(month_start)
read, cached = sum(r.read_tokens for r in rows), sum(r.cached_tokens for r in rows)
a, b, c = st.columns(3)
a.metric("Today", dollars(spent_today()), border=True)
b.metric("This month", dollars(sum(r.cost for r in rows)), border=True)
c.metric("Read from cache this month", f"{100 * cached / read:.0f}%" if read else "0%", border=True,
         help="The share of the text sent to Claude that it reread at the lower price")

if rows:
    st.subheader("This month by task", anchor=False)
    table = pd.DataFrame([{
        "Task": STEP_NAMES.get(r.step, r.step), "Model": config.MODEL_NAMES.get(r.model, r.model).split(" (")[0],
        "Calls": r.calls, "Cost": r.cost, "Saved by caching": r.saved} for r in rows])
    table = table.groupby(["Task", "Model"], as_index=False).sum().sort_values("Cost", ascending=False)
    table["Per call"] = table["Cost"] / table["Calls"]
    money = st.column_config.NumberColumn(format="$%.4f")
    st.dataframe(table, hide_index=True, column_config={
        "Cost": money, "Per call": money,
        "Saved by caching": st.column_config.NumberColumn(
            format="$%.4f", help="Below zero means text was stored for reuse, but nothing reused it within 5 minutes")})

st.subheader("Models", anchor=False)
st.write("Pick one in the sidebar. A cheaper model is enough for most jobs. For one that matters a lot, switch, then "
         "use Match everything again on that job.")
st.dataframe(pd.DataFrame([{
    "Model": config.MODEL_NAMES[model], "Reading": price["input"], "Rereading from cache": price["cached"],
    "Writing": price["output"]} for model, price in config.PRICES.items()]), hide_index=True,
    column_config={name: st.column_config.NumberColumn(format="$%.2f")
                   for name in ("Reading", "Rereading from cache", "Writing")})
st.caption("US dollars per million tokens. A token is roughly three quarters of a word.")

st.subheader("Daily limit", anchor=False)
with st.form("limit", enter_to_submit=False):
    limit = st.number_input("Stop calling Claude after this many dollars in a day", min_value=0.05,
                            value=daily_limit(), step=0.25, format="%.2f")
    if st.form_submit_button("Save limit"):
        set_daily_limit(limit)
        st.toast("Limit saved.")
        st.rerun()

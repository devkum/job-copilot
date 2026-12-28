"""
app.py: starts Job Copilot. Run it with:

    streamlit run app.py

This file only sets up the menu. Each screen is its own file in the screens folder.
(Don't rename that folder to "pages". Streamlit treats a folder with that name as the menu and can skip this file.)
Streamlit re-runs a page from top to bottom on every click, so anything that must last
is saved in the database, and Claude is only called inside a button click.
"""

import streamlit as st

from ai.client import dollars, spent_today
from career.answers import add_starter_questions
from db import database
from db.settings import choose_model, current_model, daily_limit
from jobs.matching import keep_old_matches

import config

st.set_page_config(page_title="Job Copilot", page_icon=":material/work:", layout="wide")


@st.cache_resource
def open_database():
    """Runs once when the app starts, not on every click."""
    database.connect()
    add_starter_questions()
    keep_old_matches()


open_database()

st.html("""<style>
.block-container {max-width: 1080px; padding-top: 3rem;}
h1 {font-size: 1.9rem !important;}
[data-testid='InputInstructions'] {display: none;}
</style>""")

page = st.navigation([
    st.Page("screens/home.py", title="Home", icon=":material/home:", default=True),
    st.Page("screens/find_jobs.py", title="Find jobs", icon=":material/search:"),
    st.Page("screens/tracker.py", title="Tracker", icon=":material/work:"),
    st.Page("screens/career_facts.py", title="Career facts", icon=":material/fact_check:"),
    st.Page("screens/quick_add.py", title="Quick add", icon=":material/add_circle:"),
    st.Page("screens/resume_review.py", title="Resume review", icon=":material/rate_review:"),
    st.Page("screens/answer_bank.py", title="Answer bank", icon=":material/question_answer:"),
    st.Page("screens/costs.py", title="Costs", icon=":material/payments:"),
])

# The model is picked before the page runs, so the page's cost estimates use it straight away.
with st.sidebar:
    models = list(config.PRICES)
    model = st.selectbox("Claude model", models, index=models.index(current_model()),
                         format_func=lambda m: config.MODEL_NAMES.get(m, m),
                         help="Used for everything from the next click on. The app remembers your choice.")
    if model != current_model():
        choose_model(model)
    spending = st.empty()

page.run()
spending.caption(f"Claude today: {dollars(spent_today())} of {dollars(daily_limit())}")

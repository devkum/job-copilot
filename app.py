"""
app.py: starts Job Copilot. Run it with:

    streamlit run app.py

This file only sets up the menu. Each screen is its own file in the pages folder.
Streamlit re-runs a page from top to bottom on every click, so anything that must last
is saved in the database, and Claude is only called inside a button click.
"""

import streamlit as st

from ai.client import spent_today
from career.answers import add_starter_questions
from db import database

import config

st.set_page_config(page_title="Job Copilot", page_icon=":material/work:", layout="wide")


@st.cache_resource
def open_database():
    """Runs once when the app starts, not on every click."""
    database.connect()
    add_starter_questions()


open_database()

st.html("""<style>
.block-container {max-width: 1080px; padding-top: 3rem;}
h1 {font-size: 1.9rem !important;}
[data-testid='InputInstructions'] {display: none;}
</style>""")

page = st.navigation([
    st.Page("pages/home.py", title="Home", icon=":material/home:", default=True),
    st.Page("pages/jobs.py", title="Jobs", icon=":material/work:"),
    st.Page("pages/career_facts.py", title="Career facts", icon=":material/fact_check:"),
    st.Page("pages/quick_add.py", title="Quick add", icon=":material/add_circle:"),
    st.Page("pages/resume_review.py", title="Resume review", icon=":material/rate_review:"),
    st.Page("pages/answer_bank.py", title="Answer bank", icon=":material/question_answer:"),
])
page.run()

with st.sidebar:
    st.caption(f"Claude today: \\${spent_today():.2f} of \\${config.DAILY_BUDGET_USD:.2f}")

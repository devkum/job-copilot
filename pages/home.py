"""pages/home.py: where you are, what to do next, contact details, backup."""

from datetime import date

import streamlit as st

import config
from ai.client import AIError, has_api_key
from career import store
from career.answers import list_answers
from career.files import FileProblem
from career.resume_reader import add_resume
from db.database import backup_zip
from db.models import APPROVED, DRAFT

st.title("Job Copilot")

if not has_api_key():
    st.warning("Claude is not connected yet. Copy `.env.example` to a new file named `.env`, put your API key in it, "
               "then restart the app. You can still add facts and answers by hand.")

facts = store.list_facts()
to_check = [f for f in facts if f.status == DRAFT]
approved = [f for f in facts if f.status == APPROVED]
answers = list_answers()

left, middle, right = st.columns(3)
left.metric("Facts to check", len(to_check), border=True)
middle.metric("Facts approved", len(approved), border=True)
right.metric("Questions answered", f"{sum(bool(a.answer) for a in answers)} of {len(answers)}", border=True)

if to_check:
    st.page_link("pages/career_facts.py", label="Next: check your draft facts", icon=":material/arrow_forward:")
elif approved:
    st.page_link("pages/resume_review.py", label="Next: review your resume for weak spots",
                 icon=":material/arrow_forward:")
if approved:
    st.page_link("pages/jobs.py", label="Match a job with your approved facts", icon=":material/arrow_forward:")

# --- Resume upload ---------------------------------------------------------------------
st.subheader("Add your resume")
st.write("Claude sorts it into separate facts, and the wording is copied exactly. Nothing counts until you approve it. "
         "The Word version works best.")
file = st.file_uploader("Resume file", type=config.ALLOWED_FILE_TYPES, max_upload_size=config.MAX_FILE_MB)
if st.button("Read my resume", type="primary", disabled=file is None or not has_api_key()):
    try:
        with st.spinner("Reading your resume. This can take a minute or two..."):
            st.session_state.reading_report = add_resume(file.name, file.getvalue())
        st.rerun()      # refreshes the numbers at the top of the page
    except (FileProblem, AIError) as problem:
        st.error(str(problem))

if report := st.session_state.get("reading_report"):
    message = f"Draft facts saved: {report.new_facts}. New skills: {report.new_skills}."
    if report.already_saved:
        message += f" Already saved, so skipped: {report.already_saved}."
    st.success(message)
    if report.unplaced:
        with st.expander(f"Lines not turned into facts: {len(report.unplaced)}", expanded=True):
            st.write("If any of these is real work, add it on the Career facts page.")
            for line in report.unplaced:
                st.text(line)

# --- Contact details -------------------------------------------------------------------
st.subheader("Contact details")
profile = store.get_profile()
with st.form("profile"):
    a, b = st.columns(2)
    details = {
        "full_name": a.text_input("Full name", profile.full_name),
        "headline": b.text_input("Headline", profile.headline),
        "email": a.text_input("Email", profile.email),
        "phone": b.text_input("Phone", profile.phone),
        "location": a.text_input("Location", profile.location),
        "linkedin": b.text_input("LinkedIn", profile.linkedin),
        "github": a.text_input("GitHub", profile.github),
        "summary": st.text_area("Resume summary", profile.summary, height=110),
    }
    if st.form_submit_button("Save contact details"):
        store.save_profile(**details)
        st.toast("Contact details saved.")

# --- Backup ----------------------------------------------------------------------------
st.subheader("Backup")
st.write("Everything is stored only on this PC, in the `data` folder. Download a copy now and then, and keep it "
         "somewhere private.")
# Passing the function itself means the zip is only made when you click.
st.download_button("Download a backup", backup_zip, file_name=f"job-copilot-backup-{date.today()}.zip",
                   mime="application/zip", icon=":material/download:")

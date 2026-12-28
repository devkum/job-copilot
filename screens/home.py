"""screens/home.py: where you are, what to do next, your main resume, contact details, backup."""

from datetime import date

import streamlit as st

import config
from ai.client import AIError, has_api_key
from career import resume_changes, store
from career.answers import list_answers
from career.files import FileProblem
from career.resume_reader import add_resume
from db.database import backup_zip
from db.models import APPROVED, DRAFT
from jobs import tracker
from screens.job_view import plain

st.title("Job Copilot")

if not has_api_key():
    st.warning("Claude is not connected yet. Copy `.env.example` to a new file named `.env`, put your API key in it, "
               "then restart the app. You can still add facts and answers by hand.")

facts = store.list_facts()
to_check = [f for f in facts if f.status == DRAFT]
approved = [f for f in facts if f.status == APPROVED]
answers = list_answers()

jobs = tracker.list_tracked()
resumes = tracker.main_resumes()
changes = resume_changes.open_changes()

if facts or jobs:
    st.write("Everything you add is saved on this PC, so you can close the app and carry on from here.")

# --- Applications ----------------------------------------------------------------------
if jobs:
    applied = [job for job in jobs if job.applied_on]
    numbers = {"Jobs tracked": len(jobs), "Applied": len(applied),
               **{name: sum(job.stage == stage for job in jobs)
                  for stage, name in (("interview", "In interviews"), ("offer", "Offers"), ("rejected", "Rejected"))}}
    for column, (name, number) in zip(st.columns(len(numbers)), numbers.items()):
        column.metric(name, number, border=True)

# --- What needs you --------------------------------------------------------------------
st.subheader("What needs you next")


def to_do(text: str, page: str, button: str, job_id: int | None = None) -> None:
    line, action = st.columns([5, 2], vertical_alignment="center")
    line.write(text)
    with action, st.container(horizontal_alignment="right"):
        if st.button(button, key=f"todo{page}{button}{job_id}"):
            st.session_state.open_job = job_id
            st.session_state.open_tab = None
            st.switch_page(page)


due = sorted((job for job in jobs if job.is_due), key=lambda job: job.next_step_on)
for job in due[:5]:
    to_do(f"**{plain(job.next_step)}**, {plain(job.label)} ({job.next_step_on:%d %b})", "screens/tracker.py", "Open", job.id)
if len(due) > 5:
    st.caption(f"And {len(due) - 5} more. Sort the Tracker by next step to see them all.")
open_jobs = [job for job in jobs if job.is_open]
if number := sum(not job.checked for job in open_jobs):
    to_do(f"New jobs with details to check: {number}", "screens/tracker.py", "Check jobs")
if number := sum(job.checked and job.matched and job.to_match > 0 for job in open_jobs):
    to_do(f"Jobs whose match may be out of date: {number}", "screens/tracker.py", "Update them")
if changes:
    to_do(f"Differences in your newer resume to decide on: {len(changes)}", "screens/career_facts.py", "Decide")
if to_check:
    to_do(f"Draft facts to check: {len(to_check)}", "screens/career_facts.py", "Check facts")
if number := sum(not a.answer for a in answers):
    to_do(f"Application questions without an answer: {number}", "screens/answer_bank.py", "Answer")
if approved and not jobs:
    to_do("Add your first job", "screens/tracker.py", "Add a job")
if not facts:
    st.write("Start by adding your resume below.")

coming = sorted((job for job in jobs if job.next_step_on and not job.is_due and job.stage not in ("rejected", "closed")),
                key=lambda job: job.next_step_on)
if coming:
    with st.expander(f"Coming up ({len(coming)})"):
        for job in coming[:10]:
            st.text(f"{job.next_step_on:%d %b}  {job.next_step}, {job.label}")

# --- Resume upload ---------------------------------------------------------------------
if resumes:
    st.subheader("Update your main resume")
    st.write(f"Last added: {plain(resumes[0].name)}, {resumes[0].created_at:%d %b %Y}. Approved facts: {len(approved)}.")
    st.write("Upload a newer version and you will see what is new, reworded or gone, and decide on each. Jobs you "
             "have applied to stay as they are. The others are marked if the change could affect them.")
else:
    st.subheader("Add your resume")
    st.write("Claude sorts it into separate facts, and the wording is copied exactly. Nothing counts until you "
             "approve it. The Word version works best.")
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
        message += f" Same as before: {report.already_saved}."
    if report.changes:
        message += f" Reworded, gone or otherwise different, for you to decide on: {report.changes}."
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

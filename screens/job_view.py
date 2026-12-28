"""screens/job_view.py: one job. The Tracker page shows this when you open a job. It has no menu entry of its own."""

from datetime import date

import pandas as pd
import streamlit as st

import config
from ai.client import AIError, dollars, has_api_key
from career import store
from career.answers import list_answers
from career.files import FileProblem
from db.models import AFTER_APPLYING, APPROVED, CHECKED, DRAFT, IMPORTANCE, REQUIREMENT_KINDS, TO_CHECK
from jobs import job_store, matching, tracker

LEVEL_LABELS = {"strong": "Strong match", "partial": "Partial match", "gap": "Gap"}
LEVEL_COLOURS = {"strong": "green", "partial": "orange", "gap": "gray"}
IMPORTANCE_LABELS = {"must": "Must-have", "nice": "Nice-to-have"}
STAGE_COLOURS = {"saved": "gray", "applied": "blue", "interview": "violet", "offer": "green", "rejected": "red",
                 "closed": "gray"}
MATCH, DETAILS, APPLY, APPLICATION, POST = (
    "Match", "Details and requirements", "Apply", "Application", "Original post")

state = st.session_state


def open_job(job_id: int | None, tab: str | None = None) -> None:
    """Show one job, or the list again if job_id is None. tab picks which part of the job to start on."""
    state.open_job = job_id
    state.open_tab = tab
    st.rerun()


# --- One job ---------------------------------------------------------------------------

def show_job(job) -> None:
    if st.button("Tracker", icon=":material/arrow_back:", type="tertiary"):
        open_job(None)
    title, action = st.columns([5, 2], vertical_alignment="center")
    title.title(job.title or "Untitled job", anchor=False)
    title.caption(plain("  ·  ".join(x for x in (job.company, job.location, job.employment_type, job.salary) if x)
                        or "No details found"))
    with action, st.container(horizontal_alignment="right"):
        if job.applied_on:
            st.badge(tracker.STAGE_NAMES[job.stage], color=STAGE_COLOURS[job.stage])
        elif job.stage == "closed":
            if st.button("Pick this job up again"):
                tracker.set_stage(job.id, "saved")
                st.rerun()
        elif state.get("open_tab") != APPLY and st.button("Apply to this job", type="primary"):
            open_job(job.id, APPLY)
    if job.warning:
        st.warning(plain(job.warning))

    if job.applied_on:
        names = [APPLICATION, MATCH, POST]
    else:
        names = [MATCH, DETAILS, APPLY, POST]
    start = state.get("open_tab") or (DETAILS if job.status == TO_CHECK else names[0])
    # The key changes when the job moves on, so the page then opens on the part that matters next.
    tabs = dict(zip(names, st.tabs(names, default=start if start in names else names[0],
                                   key=f"tabs{job.id}{job.status}{job.stage == 'saved'}{state.get('open_tab')}")))
    with tabs[MATCH]:
        if job.applied_on:
            show_kept_match(job)
        else:
            show_match(job)
    if job.applied_on:
        with tabs[APPLICATION]:
            show_application(job)
    else:
        with tabs[DETAILS]:
            show_details(job)
        with tabs[APPLY]:
            show_apply(job)
    with tabs[POST]:
        st.write("The full text as you pasted it. It stays the same even if the employer changes or removes the post.")
        if job.url:
            st.link_button("Open the job page", job.url, icon=":material/open_in_new:")
        with st.container(border=True):
            st.text(job.text)


def show_details(job) -> None:
    if job.status == TO_CHECK:
        st.info("Check what Claude read, correct anything that is wrong, then save. After that you can match the job.")
    with st.form(f"details{job.id}", border=False, enter_to_submit=False):
        a, b = st.columns(2)
        details = {
            "title": a.text_input("Job title", job.title),
            "company": b.text_input("Company", job.company),
            "location": a.text_input("Location", job.location),
            "employment_type": b.text_input("Employment type", job.employment_type),
            "seniority": a.text_input("Seniority", job.seniority),
            "salary": b.text_input("Salary", job.salary),
            "experience_needed": a.text_input("Experience asked for", job.experience_needed),
            "education": b.text_input("Education asked for", job.education),
            "url": st.text_input("Link", job.url),
        }
        st.markdown("**Requirements**")
        st.caption("Double-click a cell to change it. Must-haves count three times as much as nice-to-haves in the score.")
        for requirement in job.requirements:
            if requirement.warning:
                st.warning(plain(f"“{requirement.wording}”: {requirement.warning}"))
        table = pd.DataFrame([{"id": r.id, "Requirement": r.wording, "Importance": r.importance, "Type": r.kind,
                               "Remove": False} for r in job.requirements])
        # The key holds the IDs, so edits can't land on the wrong row after one is added or removed.
        edited = st.data_editor(
            table, hide_index=True, height="content", key=f"reqs{hash(tuple(table['id']))}",
            column_config={
                "id": None,
                "Requirement": st.column_config.TextColumn(width="large"),
                "Importance": st.column_config.SelectboxColumn(
                    options=IMPORTANCE, format_func=IMPORTANCE_LABELS.get, required=True),
                "Type": st.column_config.SelectboxColumn(
                    options=REQUIREMENT_KINDS, format_func=str.capitalize, required=True)})
        if st.form_submit_button("Save details", type="primary"):
            try:
                job_store.save_details(job.id, details, {
                    int(row.id): {"wording": row.Requirement, "importance": row.Importance, "kind": row.Type,
                                  "remove": bool(row.Remove)} for row in edited.itertuples()})
                state.open_tab = None
                st.toast("Details saved.")
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))

    with st.expander("Add a requirement Claude missed"), st.form(
            f"add_req{job.id}", clear_on_submit=True, border=False, enter_to_submit=False):
        wording = st.text_input("Requirement")
        a, b = st.columns(2)
        importance = a.selectbox("Importance", IMPORTANCE, format_func=IMPORTANCE_LABELS.get)
        kind = b.selectbox("Type", REQUIREMENT_KINDS, format_func=str.capitalize)
        if st.form_submit_button("Add"):
            try:
                job_store.add_requirement(job.id, wording, importance, kind)
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))

    with st.container(horizontal=True):
        if job.stage == "saved" and st.button("Not pursuing this job", icon=":material/archive:",
                                              help="Keeps it in the tracker, out of the way"):
            tracker.set_stage(job.id, "closed")
            open_job(None)
        remove_button(job)


def remove_button(job) -> None:
    if st.button("Remove this job", icon=":material/delete:", help="You can bring it back from the Tracker page"):
        job_store.remove_job(job.id)
        open_job(None)


def show_match(job) -> None:
    if job.status != CHECKED:
        st.info("Save the details first, on the Details and requirements tab.")
        return

    career = matching.approved_career()
    drafts = len(store.list_facts(DRAFT))
    unconfirmed = [e.label for e in store.list_experiences() if e.status != APPROVED and e.kind != "project"]
    if not career.facts:
        st.warning("You have no approved facts yet, and only approved facts are used.")
        st.page_link("screens/career_facts.py", label="Approve some facts", icon=":material/arrow_forward:")
        return

    fit = matching.fit_score(job)
    waiting = matching.to_match(job, career)
    if waiting:
        if job.matched_at:
            st.warning(f"Your facts or this job's requirements changed after the last match. That could affect "
                       f"{len(waiting)} of the {len(job.requirements)} requirements, so only those need matching again.")
        else:
            st.write(f"This compares {len(waiting)} requirements with your {len(career.facts)} approved facts.")
        if drafts:
            st.caption(f"Draft facts that won't be used: {drafts}. Approve them first if they matter for this job.")
    if unconfirmed:
        st.warning("Dates and degrees are only used once confirmed. Click “Details are right” on the Career facts page "
                   "for: " + "; ".join(unconfirmed))
    if career.unclear_dates:
        st.warning("Years of experience may be too low, because the month and year aren't clear for: "
                   + "; ".join(e.label for e in career.unclear_dates))

    if waiting:
        label = f"Update {len(waiting)}" if job.matched_at else "Match with my facts"
        cost = matching.estimate([len(waiting)])
    else:
        label, cost = "Match everything again", matching.estimate([len(job.requirements)])
    if st.button(label, type="primary" if waiting else "secondary", disabled=not has_api_key(),
                 help="For example after switching to another model in the sidebar" if not waiting else None):
        try:
            with st.spinner("Comparing the job with your facts. This can take a minute..."):
                matching.match_job(job.id, everything=not waiting)
            st.rerun()
        except AIError as problem:
            st.error(str(problem))
    model = config.MODEL_NAMES.get(job.matched_model, "").split(" (")[0]
    st.caption(f"Roughly {dollars(cost)} with the model chosen in the sidebar."
               + (f" Last matched {job.matched_at:%d %b %Y}" + (f" with {model}." if model else ".")
                  if job.matched_at else ""))
    if fit:
        show_score(tracker.requirement_rows(job), fit)
        show_requirements(tracker.requirement_rows(job))


def show_kept_match(job) -> None:
    """The match as it was on the day you applied."""
    rows = tracker.applied_record(job).get("requirements", [])
    st.info(f"This is how the job matched your facts when you recorded the application on {applied_day(job)}. "
            "Later changes to your facts or resume don't alter it.")
    fit = matching.score_of([(row["importance"], row["level"]) for row in rows])
    if fit:
        show_score(rows, fit)
        show_requirements(rows, kept=True)
    else:
        st.write("You applied before this job was fully matched, so there is no score. These were its requirements:")
        for row in rows:
            st.text(f"{IMPORTANCE_LABELS[row['importance']]}: {row['wording']}")


# --- Applying --------------------------------------------------------------------------

def applied_day(job) -> str:
    return f"{job.applied_on:%d %b %Y}"


def show_apply(job) -> None:
    if job.stage == "closed":
        st.info("You put this job aside. Pick it up again to apply.")
        return

    st.subheader("1. Choose your resume", anchor=False)
    st.write("Use your main resume for now. The next version of the app will write a resume for this job here, "
             "from your approved facts.")
    waiting = len(matching.to_match(job))
    if job.matched_at and waiting:
        st.warning("This job's match isn't based on your newest facts. Update it on the Match tab first if you want "
                   "to see where you stand.")
    if gaps := [r.wording for r in job.requirements if r.match and r.match.level == "gap" and r.importance == "must"]:
        with st.expander(f"Must-haves your facts don't show ({len(gaps)})"):
            for gap in gaps:
                st.text(gap)

    st.subheader("2. Fill in the application", anchor=False)
    if job.url:
        st.link_button("Open the job page", job.url, icon=":material/open_in_new:", type="primary")
    else:
        link, save = st.columns([5, 1], vertical_alignment="bottom")
        address = link.text_input("Link to the job page", placeholder="https://", key=f"link{job.id}")
        if save.button("Save link", disabled=not address.strip()):
            try:
                job_store.save_link(job.id, address)
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))
    with st.expander("Your details and answers, ready to copy"):
        profile = store.get_profile()
        details = [("Name", profile.full_name), ("Email", profile.email), ("Phone", profile.phone),
                   ("LinkedIn", profile.linkedin), ("GitHub", profile.github)]
        details += [(a.question, a.answer) for a in list_answers() if a.answer]
        for label, value in details:
            if value:
                st.caption(plain(label))
                st.code(value, language=None, wrap_lines=True)
        st.page_link("screens/answer_bank.py", label="Add more answers", icon=":material/arrow_forward:")

    st.subheader("3. Record it", anchor=False)
    st.write("Do this after you have submitted the application. It keeps this job, its match and the resume you sent "
             "exactly as they are now.")
    resumes = {r.id: r for r in tracker.main_resumes()}
    OTHER, NONE = "other", "none"
    choice = st.selectbox(
        "Which resume did you send?", [*resumes, NONE, OTHER], key=f"sent{job.id}",
        format_func=lambda i: {OTHER: "Another file", NONE: "Don't record one"}.get(i) or
        f"{resumes[i].name} (added {resumes[i].created_at:%d %b %Y})")
    file = st.file_uploader("The file you sent", type=config.ALLOWED_FILE_TYPES, max_upload_size=config.MAX_FILE_MB,
                            key=f"file{job.id}") if choice == OTHER else None
    day = st.date_input("Date you applied", date.today(), max_value=date.today(), format="DD/MM/YYYY",
                        key=f"day{job.id}")
    if st.button("I have applied", type="primary", icon=":material/check:", disabled=choice == OTHER and not file):
        try:
            tracker.record_application(job.id, day, resume=resumes.get(choice),
                                       file=(file.name, file.getvalue()) if file else None)
            open_job(job.id)
        except (ValueError, FileProblem) as problem:
            st.error(str(problem))


def show_application(job) -> None:
    a, b = st.columns(2)
    a.metric("Applied on", applied_day(job), border=True)
    b.metric("Fit score that day", f"{job.applied_fit}%" if job.applied_fit is not None else "Not matched", border=True)

    stage = st.segmented_control("Where it stands", AFTER_APPLYING, default=job.stage, required=True,
                                 format_func=tracker.STAGE_NAMES.get, key=f"stage{job.id}")
    if stage != job.stage:
        tracker.set_stage(job.id, stage)
        st.rerun()
    show_plan(job)

    st.subheader("What you sent", anchor=False)
    record = tracker.applied_record(job)
    if sent := tracker.sent_resume(job):
        st.download_button(f"Download {sent[0]}", sent[1], file_name=sent[0], icon=":material/download:")
    else:
        st.write(record.get("resume_name") or "No resume was recorded.")
    if job.url:
        st.link_button("Open the job page", job.url, icon=":material/open_in_new:")

    st.subheader("History", anchor=False)
    for event in tracker.history(job.id):
        st.text(f"{event.created_at:%d %b %Y}  {event.what}")

    with st.container(horizontal=True):
        with st.popover("I haven't applied after all"):
            st.write("This deletes the saved copy of the match and the application date. The job goes back to "
                     "Not applied yet.")
            if st.button("Yes, undo it"):
                tracker.undo_application(job.id)
                open_job(job.id)
        remove_button(job)


def show_plan(job) -> None:
    """The next step, its date, and notes."""
    with st.form(f"plan{job.id}{job.next_step}{job.next_step_on}", enter_to_submit=False):
        a, b = st.columns([3, 1])
        step = a.text_input("Next step", job.next_step, placeholder="Such as Interview with the hiring manager")
        day = b.date_input("On", job.next_step_on, format="DD/MM/YYYY")
        notes = st.text_area("Notes", job.notes, height=90)
        if st.form_submit_button("Save"):
            try:
                tracker.save_plan(job.id, step, day, notes)
                st.toast("Saved.")
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))


# --- Drawing a match -------------------------------------------------------------------

def show_score(rows, fit) -> None:
    levels = [row["level"] for row in rows]
    columns = st.columns(4)
    columns[0].metric("Fit score", f"{fit.percent}%", border=True)
    for column, (level, label) in zip(columns[1:], LEVEL_LABELS.items()):
        column.metric(label, levels.count(level), border=True)
    st.caption("The score shows how much of the job your approved facts cover. It is not your chance of an interview.")

    with st.expander("How the score is worked out"):
        points, weights = config.LEVEL_POINTS, config.IMPORTANCE_WEIGHTS
        st.write(f"A strong match earns {points['strong']:g}, a partial match {points['partial']:g} and a gap "
                 f"{points['gap']:g}. Must-haves are multiplied by {weights['must']} and nice-to-haves by "
                 f"{weights['nice']}.")
        table = pd.DataFrame([{
            "": IMPORTANCE_LABELS[row["importance"]] + "s", "Strong": row["strong"], "Partial": row["partial"],
            "Gap": row["gap"], "Points earned": row["earned"], "Points possible": row["possible"]}
            for row in fit.rows])
        st.dataframe(table, hide_index=True, column_config={
            name: st.column_config.NumberColumn(format="%.1f") for name in ("Points earned", "Points possible")})
        st.write(f"{fit.earned:g} out of {fit.possible:g} points is {fit.percent}%.")


def show_requirements(rows, kept: bool = False) -> None:
    notes = sum(bool(row["code_note"]) for row in rows)
    if notes:
        st.warning(f"Worth a second look: {notes}. These are marked below, where the app's own check disagrees "
                   "with Claude. The score uses the level shown.")
    counts = {level: sum(row["level"] == level for row in rows) for level in LEVEL_LABELS}
    view = st.segmented_control(
        "Show", ["all", *LEVEL_LABELS], default="all", required=True, label_visibility="collapsed",
        format_func=lambda v: f"All ({len(rows)})" if v == "all" else f"{LEVEL_LABELS[v]} ({counts[v]})")

    for level in LEVEL_LABELS if view == "all" else [view]:
        # Must-haves first.
        for row in sorted((row for row in rows if row["level"] == level),
                          key=lambda row: IMPORTANCE.index(row["importance"])):
            show_requirement(row)
    if view in ("all", "gap") and counts["gap"] and not kept:
        st.write("If you have done something listed as a gap, add it as a fact and match again. If you haven't, "
                 "it stays a gap and won't go on your resume.")
        st.page_link("screens/quick_add.py", label="Add missing work", icon=":material/arrow_forward:")


def show_requirement(row) -> None:
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(LEVEL_LABELS[row["level"]], color=LEVEL_COLOURS[row["level"]])
            st.caption(f"{IMPORTANCE_LABELS[row['importance']]}  ·  {row['kind'].capitalize()}")
        st.markdown(f"**{plain(row['wording'])}**")
        if row["explanation"]:
            st.caption(plain(row["explanation"]))
        for line in row["evidence"]:
            st.text(line)
        if row["missing"]:
            st.caption(plain(f"Not shown: {row['missing']}"))
        if row["code_note"]:
            st.warning(plain(row["code_note"]))
        if row["job_text"] and row["job_text"] != row["wording"]:
            with st.expander("What the post says"):
                st.text(row["job_text"])


def plain(text: str) -> str:
    """Stop characters such as $ or * in Claude's text from being read as formatting."""
    for mark in "\\`*_[]$~:#<>":
        text = text.replace(mark, "\\" + mark)
    return text

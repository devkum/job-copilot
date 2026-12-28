"""pages/jobs.py: save a job post, check what Claude read, and see how your facts match it."""

import pandas as pd
import streamlit as st

import config
from ai.client import AIError, has_api_key
from career import store
from career.files import FileProblem
from db.models import APPROVED, CHECKED, DRAFT, IMPORTANCE, REQUIREMENT_KINDS, TO_CHECK
from jobs import job_store, matching
from jobs.job_reader import AlreadySaved, add_job

LEVEL_LABELS = {"strong": "Strong match", "partial": "Partial match", "gap": "Gap"}
LEVEL_COLOURS = {"strong": "green", "partial": "orange", "gap": "gray"}
IMPORTANCE_LABELS = {"must": "Must-have", "nice": "Nice-to-have"}

state = st.session_state


def open_job(job_id: int | None) -> None:
    state.open_job = job_id
    st.rerun()


# --- The list of jobs, and adding one --------------------------------------------------

def show_list() -> None:
    st.title("Jobs")
    st.write("Paste a job post to see which of your approved facts support each requirement, and where the gaps are.")
    show_add_form()

    jobs = job_store.list_jobs()
    if jobs:
        st.subheader("Saved jobs", anchor=False)
    for job in jobs:
        with st.container(border=True):
            text, score, button = st.columns([5, 2, 2], vertical_alignment="center")
            text.text(job.label)
            text.caption("  ·  ".join(x for x in (job.location, f"Saved {job.created_at:%d %b %Y}") if x))
            fit = matching.fit_score(job)
            if job.status == TO_CHECK:
                score.caption("Details to check")
            elif fit is None or matching.is_out_of_date(job):
                score.caption("Ready to match")
            else:
                score.markdown(f"**{fit.percent}%** fit")
            with button, st.container(horizontal_alignment="right"):
                if st.button("Open", key=f"open{job.id}"):
                    open_job(job.id)

    if removed := job_store.list_jobs(removed=True):
        with st.expander(f"Removed jobs ({len(removed)})"):
            for job in removed:
                text, button = st.columns([5, 2], vertical_alignment="center")
                text.text(job.label)
                with button, st.container(horizontal_alignment="right"):
                    if st.button("Bring back", key=f"back{job.id}"):
                        job_store.bring_back(job.id)
                        st.rerun()


def show_add_form() -> None:
    # A new key after each save gives an empty form. A failed try keeps what you pasted.
    turn = state.setdefault("job_form", 0)
    text = st.text_area("Job post", height=220, key=f"job_text{turn}",
                        placeholder="Open the job page, copy all of its text and paste it here")
    link = st.text_input("Link to the job (optional)", key=f"job_link{turn}", placeholder="https://",
                         help="Kept so you can find the job again. The app does not open it.")
    if not has_api_key():
        st.info("Reading a job needs your Claude API key. See the Home page.")

    def read(save_anyway: bool = False) -> None:
        try:
            with st.spinner("Reading the job post. This can take a minute..."):
                job_id = add_job(text, link, save_anyway=save_anyway)
        except AlreadySaved as repeat:
            state.repeat = (str(repeat), repeat.job.id, text, link)
            st.rerun()
        except (AIError, FileProblem) as problem:
            st.error(str(problem))
            return
        state.pop("repeat", None)
        state.job_form = turn + 1
        open_job(job_id)

    # The warning only applies to the exact text and link it was about.
    message, repeat_id, *about = state.get("repeat", ("", None))
    if message and about == [text, link]:
        st.warning(message)
        with st.container(horizontal=True):
            if st.button("Open the saved one", type="primary"):
                del state.repeat
                state.job_form = turn + 1
                open_job(repeat_id)
            if st.button("Save this one too"):
                read(save_anyway=True)
    elif st.button("Read this job", type="primary", disabled=not has_api_key()):
        read()


# --- One job ---------------------------------------------------------------------------

def show_job(job) -> None:
    if st.button("All jobs", icon=":material/arrow_back:", type="tertiary"):
        open_job(None)
    st.title(job.title or "Untitled job", anchor=False)
    st.caption("  ·  ".join(x for x in (job.company, job.location, job.employment_type, job.salary) if x)
               or "No details found")
    if job.warning:
        st.warning(job.warning)

    # The key changes once details are saved, so the page then opens on the match.
    names = ["Match", "Details and requirements", "Original post"]
    match_tab, details_tab, post_tab = st.tabs(
        names, default=names[1] if job.status == TO_CHECK else names[0], key=f"tabs{job.id}{job.status}")
    with match_tab:
        show_match(job)
    with details_tab:
        show_details(job)
    with post_tab:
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

    if st.button("Remove this job", icon=":material/delete:"):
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
        st.page_link("pages/career_facts.py", label="Approve some facts", icon=":material/arrow_forward:")
        return

    fit = matching.fit_score(job)
    old = matching.is_out_of_date(job)
    if fit is None or old:
        if old:
            st.warning("Your facts or this job's requirements have changed since the last match. Match again to update it.")
        elif job.matched_at:
            st.warning("Some requirements have no match yet. Match again to update it.")
        st.write(f"This compares {len(job.requirements)} requirements with your {len(career.facts)} approved facts.")
        if drafts:
            st.caption(f"Draft facts that won't be used: {drafts}. Approve them first if they matter for this job.")
    if unconfirmed:
        st.warning("Dates and degrees are only used once confirmed. Click “Details are right” on the Career facts page "
                   "for: " + "; ".join(unconfirmed))
    if career.unclear_dates:
        st.warning("Years of experience may be too low, because the month and year aren't clear for: "
                   + "; ".join(e.label for e in career.unclear_dates))

    if st.button("Match again" if job.matched_at else "Match with my facts",
                 type="primary" if fit is None or old else "secondary", disabled=not has_api_key()):
        try:
            with st.spinner("Comparing the job with your facts. This can take a minute or two..."):
                matching.match_job(job.id)
            st.rerun()
        except AIError as problem:
            st.error(str(problem))
    if fit:
        show_score(job, fit)
        show_requirements(job)


def show_score(job, fit) -> None:
    levels = [r.match.level for r in job.requirements]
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


def show_requirements(job) -> None:
    notes = sum(bool(r.match.code_note) for r in job.requirements)
    if notes:
        st.warning(f"Worth a second look: {notes}. These are marked below, where the app's own check disagrees "
                   "with Claude. The score uses the level shown.")
    counts = {level: sum(r.match.level == level for r in job.requirements) for level in LEVEL_LABELS}
    view = st.segmented_control(
        "Show", ["all", *LEVEL_LABELS], default="all", required=True, label_visibility="collapsed",
        format_func=lambda v: f"All ({len(job.requirements)})" if v == "all" else f"{LEVEL_LABELS[v]} ({counts[v]})")

    for level in LEVEL_LABELS if view == "all" else [view]:
        # Must-haves first.
        for requirement in sorted((r for r in job.requirements if r.match.level == level),
                                  key=lambda r: IMPORTANCE.index(r.importance)):
            show_requirement(requirement)
    if view in ("all", "gap") and counts["gap"]:
        st.write("If you have done something listed as a gap, add it as a fact and match again. If you haven't, "
                 "it stays a gap and won't go on your resume.")
        st.page_link("pages/quick_add.py", label="Add missing work", icon=":material/arrow_forward:")


def show_requirement(requirement) -> None:
    match = requirement.match
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(LEVEL_LABELS[match.level], color=LEVEL_COLOURS[match.level])
            st.caption(f"{IMPORTANCE_LABELS[requirement.importance]}  ·  {requirement.kind.capitalize()}")
        st.markdown(f"**{plain(requirement.wording)}**")
        if match.explanation:
            st.caption(plain(match.explanation))
        for fact in match.facts:
            st.text(f"{fact.code}  {fact.wording}")
        for entry in match.experiences:
            dates = " to ".join(d for d in (entry.start_date, entry.end_date) if d)
            st.text(f"{entry.code}  {entry.label}" + (f" ({dates})" if dates else ""))
        if match.missing:
            st.caption(plain(f"Not shown: {match.missing}"))
        if match.code_note:
            st.warning(plain(match.code_note))
        if requirement.job_text and requirement.job_text != requirement.wording:
            with st.expander("What the post says"):
                st.text(requirement.job_text)


def plain(text: str) -> str:
    """Stop characters such as $ or * in Claude's text from being read as formatting."""
    for mark in "\\`*_[]$~:#<>":
        text = text.replace(mark, "\\" + mark)
    return text


current = job_store.get_job(state.open_job) if state.get("open_job") else None
if current is None:
    show_list()
else:
    show_job(current)

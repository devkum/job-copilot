"""screens/career_facts.py: check, edit, approve, add and remove facts, jobs and skills."""

import pandas as pd
import streamlit as st

from career import resume_changes, store
from db.models import APPROVED, CATEGORIES, DRAFT, EXPERIENCE_KINDS, REMOVED

STATUS_VIEWS = {"To check": DRAFT, "Approved": APPROVED, "Removed": REMOVED}

st.title("Career facts")
st.write("Resumes will be built only from facts you approve here.")

experiences = store.list_experiences()
skill_names = [skill.name for skill in store.list_skills()]
experience_labels = {e.id: e.label for e in experiences}


def choose_experience(current: int | None, key: str) -> int | None:
    options = [None, *experience_labels]
    return st.selectbox("Job or project", options, key=key,
                        index=options.index(current) if current in options else 0,
                        format_func=lambda i: experience_labels.get(i, "Not linked"))


@st.dialog("Edit fact", width="large")
def edit_fact(fact):
    wording = st.text_area("Wording", fact.wording, height=130)
    if fact.original_wording != fact.wording:
        st.caption(f"Original: {fact.original_wording}")
    experience_id = choose_experience(fact.experience_id, "edit_experience")
    work_area = st.text_input("Work area", fact.work_area, help="The part of the job it belongs to, for example Pricing")
    category = st.selectbox("Type", CATEGORIES, index=CATEGORIES.index(fact.category), format_func=str.capitalize)
    current = [s.name for s in fact.skills]
    skills = st.multiselect("Skills it shows", sorted({*skill_names, *current}), current, accept_new_options=True)
    notes = st.text_area("Notes", fact.notes, height=90, help="Context for later: how you measured it, who was involved")
    if st.button("Save", type="primary"):
        try:
            store.update_fact(fact.id, wording=wording, experience_id=experience_id, work_area=work_area,
                              category=category, skills=skills, notes=notes)
            st.rerun()
        except ValueError as problem:
            st.error(str(problem))


@st.dialog("Edit job or project", width="large")
def edit_experience(experience):
    kind = st.selectbox("Type", EXPERIENCE_KINDS, index=EXPERIENCE_KINDS.index(experience.kind),
                        format_func=str.capitalize)
    a, b = st.columns(2)
    fields = {
        "organisation": a.text_input("Company, project or college", experience.organisation),
        "title": b.text_input("Job title or degree", experience.title),
        "start_date": a.text_input("Start", experience.start_date),
        "end_date": b.text_input("End", experience.end_date),
        "location": a.text_input("Location", experience.location),
    }
    save, remove = st.columns(2)
    try:
        if save.button("Save", type="primary"):
            store.update_experience(experience.id, kind=kind, **fields)
            st.rerun()
        if remove.button("Remove this entry"):
            store.remove_experience(experience.id)
            st.rerun()
    except ValueError as problem:
        st.error(str(problem))


def show_fact(fact):
    with st.container(border=True):
        text, buttons = st.columns([5, 3], vertical_alignment="center")
        with text:
            st.text(fact.wording)
            details = [fact.code, fact.category.capitalize(), *(s.name for s in fact.skills)]
            st.caption("  ·  ".join(details))
            if fact.warning and fact.status != REMOVED:
                st.warning(fact.warning)
        with buttons, st.container(horizontal=True, horizontal_alignment="right"):
            if fact.status == REMOVED:
                if st.button("Bring back", key=f"back{fact.id}"):
                    store.set_fact_status([fact.id], DRAFT)
                    st.rerun()
                return
            if fact.status == DRAFT and st.button("Approve", key=f"ok{fact.id}", type="primary"):
                store.set_fact_status([fact.id], APPROVED)
                st.rerun()
            if st.button("Edit", key=f"edit{fact.id}"):
                edit_fact(fact)
            if st.button("Remove", key=f"remove{fact.id}"):
                store.set_fact_status([fact.id], REMOVED)
                st.rerun()


changes = resume_changes.open_changes()
if changes:
    st.info(f"Your newer resume differs from what the app has. To decide on: {len(changes)}, on the Resume changes tab.")
facts_tab, changes_tab, add_tab, skills_tab = st.tabs(["Facts", "Resume changes", "Add by hand", "Skills"])

# --- Resume changes --------------------------------------------------------------------
CHANGE_LABELS = {"changed": "Reworded", "gone": "Not in the new resume", "end date": "New end date",
                 "headline": "New headline", "summary": "New summary"}
with changes_tab:
    if not changes:
        st.write("When you upload a newer version of your resume on the Home page, anything that was reworded or "
                 "left out is listed here. New bullets go to the Facts tab.")
    for change in changes:
        with st.container(border=True):
            st.badge(CHANGE_LABELS[change.kind], color="orange" if change.kind == "gone" else "blue")
            about = change.fact.experience if change.fact else change.experience
            st.caption("  ·  ".join(x for x in (change.fact and change.fact.code, about and about.label) if x)
                       or "Your profile")
            if change.kind == "gone":
                st.text(resume_changes.current_text(change))
                accept, keep = "Remove this fact", "Keep it"
            else:
                before, after = st.columns(2)
                before.caption("Now")
                before.text(resume_changes.current_text(change))
                after.caption("In the new resume")
                after.text(change.new_text)
                accept, keep = "Use the new one", "Keep the current one"
            with st.container(horizontal=True):
                if st.button(accept, key=f"accept{change.id}", type="primary" if change.kind != "gone" else "secondary"):
                    resume_changes.accept(change.id)
                    st.rerun()
                if st.button(keep, key=f"keep{change.id}"):
                    resume_changes.keep(change.id)
                    st.rerun()

# --- Facts -----------------------------------------------------------------------------
with facts_tab:
    all_facts = {name: store.list_facts(status) for name, status in STATUS_VIEWS.items()}
    view = st.segmented_control("Show", list(STATUS_VIEWS), default="To check", required=True,
                                label_visibility="collapsed",
                                format_func=lambda name: f"{name} ({len(all_facts[name])})")
    facts = all_facts[view]
    if not facts:
        st.info({"To check": "Nothing to check. Add your resume on the Home page, or use Quick add.",
                 "Approved": "No approved facts yet.", "Removed": "Nothing removed."}[view])

    for experience in [*experiences, None]:
        group = [f for f in facts if f.experience_id == (experience.id if experience else None)]
        waiting = experience is not None and experience.status == DRAFT and view == "To check"
        if not group and not waiting:
            continue

        if experience:
            title, buttons = st.columns([5, 2], vertical_alignment="bottom")
            title.subheader(experience.label, anchor=False)
            dates = " to ".join(d for d in (experience.start_date, experience.end_date) if d)
            title.caption("  ·  ".join(x for x in (dates, experience.location) if x) or "No dates")
            with buttons, st.container(horizontal=True, horizontal_alignment="right"):
                if experience.status == DRAFT and st.button("Details are right", key=f"exp_ok{experience.id}"):
                    store.update_experience(experience.id, status=APPROVED)
                    st.rerun()
                if st.button("Edit", key=f"exp_edit{experience.id}"):
                    edit_experience(experience)
        else:
            st.subheader("Not linked to a job", anchor=False)

        # Work areas keep the order they had on the resume.
        for area in dict.fromkeys(f.work_area for f in group):
            in_area = [f for f in group if f.work_area == area]
            if area:
                st.markdown(f"**{area}**")
            for fact in in_area:
                show_fact(fact)
            # Facts with a warning are left out, so they always get a look of their own.
            clean = [f.id for f in in_area if f.status == DRAFT and not f.warning]
            if len(clean) > 1 and st.button(f"Approve these {len(clean)}", key=f"all{clean[0]}",
                                            icon=":material/done_all:"):
                store.set_fact_status(clean, APPROVED)
                st.rerun()

# --- Add by hand -----------------------------------------------------------------------
with add_tab:
    st.write("For something you can already word yourself. It is approved as soon as you save it.")
    with st.form("add_fact", clear_on_submit=True, enter_to_submit=False):
        wording = st.text_area("What did you do?", height=110)
        experience_id = choose_experience(None, "add_experience")
        a, b = st.columns(2)
        work_area = a.text_input("Work area (optional)")
        category = b.selectbox("Type", CATEGORIES, format_func=str.capitalize)
        skills = st.multiselect("Skills it shows", skill_names, accept_new_options=True)
        notes = st.text_area("Notes (optional)", height=70)
        if st.form_submit_button("Save fact", type="primary"):
            try:
                code = store.add_fact_by_hand(wording=wording, experience_id=experience_id, work_area=work_area,
                                              category=category, skills=skills, notes=notes)
                st.toast(f"Saved as {code}.")
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))

    with st.expander("Add a job, project or degree"), st.form("add_exp", clear_on_submit=True, enter_to_submit=False):
        a, b = st.columns(2)
        new = {
            "organisation": a.text_input("Company, project or college"),
            "title": b.text_input("Job title or degree"),
            "start_date": a.text_input("Start"),
            "end_date": b.text_input("End"),
            "location": a.text_input("Location"),
            "kind": b.selectbox("Type", EXPERIENCE_KINDS, format_func=str.capitalize),
        }
        if st.form_submit_button("Save"):
            try:
                store.add_experience(status=APPROVED, **new)
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))

# --- Skills ----------------------------------------------------------------------------
with skills_tab:
    st.write("Tick a skill if you could answer interview questions about it. "
             "Facts shows how many of your facts mention it.")
    if repeats := store.possible_repeats():
        with st.container(border=True):
            st.markdown("**Possible repeats**")
            st.write("Merge a pair if both names mean the same skill. Your facts keep their wording.")
            for listed, extra in repeats:
                names, button = st.columns([5, 3], vertical_alignment="center")
                names.text(f"{extra.name}  and  {listed.name}")
                with button, st.container(horizontal_alignment="right"):
                    if st.button(f"Keep only {listed.name}", key=f"merge{extra.id}"):
                        store.merge_skills(listed.id, extra.id)
                        st.rerun()

    skills = store.list_skills()
    if skills:
        table = pd.DataFrame([{"id": s.id, "Approved": s.status == APPROVED, "Skill": s.name, "Group": s.group,
                               "Facts": len(store.active_facts(s)), "Remove": False} for s in skills])
        edited = st.data_editor(table, hide_index=True, disabled=["Skill", "Group", "Facts"], key="skills_table",
                                column_config={"id": None}, height="content")
        if st.button("Save skills", type="primary"):
            store.set_skill_status({
                int(row.id): REMOVED if row.Remove else APPROVED if row.Approved else DRAFT
                for row in edited.itertuples()})
            st.toast("Skills saved.")
            st.rerun()
    else:
        st.info("No skills yet. They are added when your resume is read.")

    with st.form("add_skill", clear_on_submit=True):
        a, b = st.columns(2)
        name, group = a.text_input("New skill"), b.text_input("Group (optional)")
        if st.form_submit_button("Add skill"):
            try:
                store.add_skill(name, group)
                st.rerun()
            except ValueError as problem:
                st.error(str(problem))

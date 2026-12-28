"""screens/resume_review.py: weak spots in your main resume, with a question to fix each one."""

import streamlit as st

from ai.client import AIError, has_api_key
from career import review, store

st.title("Resume review")
st.write("Looks for vague, long or unclear bullets and asks you about each one. "
         "It never guesses an answer, and nothing changes until you accept it.")

if not store.list_facts():
    st.info("Add your resume on the Home page first.")
    st.stop()

if st.button("Review my resume", type="primary", disabled=not has_api_key()):
    try:
        with st.spinner("Reviewing. This can take a minute or two..."):
            review.run_review()
        st.session_state.reviewed = True
        st.rerun()
    except AIError as problem:
        st.error(str(problem))
if not has_api_key():
    st.caption("This needs your Claude API key.")

notes = review.open_notes()
if notes:
    st.subheader(f"{len(notes)} to look at", anchor=False)
elif st.session_state.get("reviewed"):
    st.success("No open comments.")

for note in notes:
    with st.container(border=True):
        st.caption(f"{note.fact.code}  ·  {note.fact.experience.label if note.fact.experience else 'Not linked'}"
                   f"  ·  {note.issue.capitalize()}")
        st.text(note.fact.wording)
        st.text(f"{note.comment} {note.question}")

        if note.suggestion:
            wording = st.text_area("Suggested wording (you can edit it)", note.suggestion, key=f"new{note.id}",
                                   height=110)
            if note.warning:
                st.warning(f"{note.warning} Use this wording only if that is true.")
            with st.container(horizontal=True):
                if st.button("Use this wording", key=f"use{note.id}", type="primary"):
                    try:
                        review.accept_wording(note.id, wording)
                        st.rerun()
                    except ValueError as problem:
                        st.error(str(problem))
                if st.button("Keep the current one", key=f"keep{note.id}"):
                    review.dismiss(note.id)
                    st.rerun()
        else:
            answer = st.text_area("Your answer", note.answer, key=f"answer{note.id}", height=80)
            with st.container(horizontal=True):
                if st.button("Suggest new wording", key=f"suggest{note.id}", type="primary",
                             disabled=not has_api_key()):
                    try:
                        with st.spinner("Rewriting..."):
                            review.suggest_wording(note.id, answer)
                        st.rerun()
                    except AIError as problem:
                        st.error(str(problem))
                if st.button("Leave as it is", key=f"skip{note.id}"):
                    review.dismiss(note.id)
                    st.rerun()

lonely = review.skills_without_example()
if lonely:
    st.subheader("Skills with no example", anchor=False)
    st.write("These are on your skills list, but no fact uses that exact name. An interviewer may ask where you used "
             "them. If a fact shows the skill in other words, link it with Edit on the Career facts page.")
    st.text(", ".join(lonely))

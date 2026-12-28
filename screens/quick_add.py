"""screens/quick_add.py: rough note, then questions, then draft facts."""

import streamlit as st

import config
from ai.client import AIError, has_api_key
from career import quick_add, store
from career.files import FileProblem, read_file, read_github_readme

st.title("Quick add")
st.write("Tell the app about work it doesn't know yet. Claude asks a few questions, then drafts facts for you to check.")

if not has_api_key():
    st.info("This page needs your Claude API key. Until then, use Add by hand on the Career facts page.")
    st.stop()

state = st.session_state
if saved := state.pop("quick_saved", None):
    st.success(f"Draft facts saved: {saved}.")
    st.page_link("screens/career_facts.py", label="Check them now", icon=":material/arrow_forward:")

if "quick" not in state:
    # --- Step 1: the note --------------------------------------------------------------
    note = st.text_area("What did you work on?", height=160,
                        placeholder="Rough is fine: what it was, what you did, what changed because of it")
    link = st.text_input("GitHub repo (optional)", placeholder="https://github.com/name/project",
                         help="The app reads the README of a public repo")
    file = st.file_uploader("Document (optional)", type=config.ALLOWED_FILE_TYPES, max_upload_size=config.MAX_FILE_MB)
    st.caption("The note and anything you attach are sent to Claude. Don't attach confidential work documents.")

    if st.button("Continue", type="primary", disabled=not note.strip()):
        try:
            with st.spinner("Reading and preparing questions..."):
                documents = []
                if link.strip():
                    documents.append(read_github_readme(link))
                if file:
                    documents.append("\n".join(read_file(file.name, file.getvalue())))
                material = quick_add.build_material(note, "\n\n".join(documents))
                reply = quick_add.ask_questions(material)
            state.quick = {
                "material": material, "understood": reply.understood, "questions": reply.questions,
                "name": link.strip() or (file.name if file else "Quick note"),
                "kind": "repo" if link.strip() else "document" if file else "note"}
            st.rerun()
        except (AIError, FileProblem) as problem:
            st.error(str(problem))
else:
    # --- Step 2: the questions ---------------------------------------------------------
    quick = state.quick
    st.markdown("**What Claude understood**")
    st.text(quick["understood"])
    st.write("Answer what you can. Anything you leave blank is left out of the facts.")
    answers = []
    for number, question in enumerate(quick["questions"]):
        answers.append((question, st.text_area(question, key=f"quick_answer{number}", height=80)))

    experiences = {e.id: e.label for e in store.list_experiences()}
    NEW = "new"
    choice = st.selectbox("Which job or project is this part of?", [NEW, *experiences],
                          format_func=lambda i: experiences.get(i, "A new project"))
    new_name = st.text_input("Project name") if choice == NEW else ""

    with st.container(horizontal=True):
        if st.button("Draft the facts", type="primary", disabled=choice == NEW and not new_name.strip()):
            try:
                with st.spinner("Drafting facts..."):
                    # The project is only created once Claude has replied, so a failed try leaves nothing behind.
                    count = quick_add.save_facts(
                        quick["name"], quick["material"], answers, None if choice == NEW else choice, quick["kind"],
                        new_project=new_name.strip())
                for key in [k for k in state if str(k).startswith("quick_answer")]:
                    del state[key]
                del state.quick
                state.quick_saved = count
                st.rerun()
            except (AIError, FileProblem) as problem:
                st.error(str(problem))
        if st.button("Start over"):
            del state.quick
            st.rerun()

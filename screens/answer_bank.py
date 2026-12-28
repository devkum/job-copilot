"""screens/answer_bank.py: your standard answers for application forms."""

import streamlit as st

from career import answers as bank

st.title("Answer bank")
st.write("Save your answers to the questions application forms keep asking. They are never sent to Claude from this page.")
st.caption("Leave out passwords, ID numbers and diversity questions. You will fill those in yourself on each form.")

rows = bank.list_answers()
with st.form("answers", border=False, enter_to_submit=False):
    values = {}
    for topic in dict.fromkeys(row.topic for row in rows):
        st.subheader(topic, anchor=False)
        for row in (r for r in rows if r.topic == topic):
            text, tick = st.columns([4, 1], vertical_alignment="bottom")
            answer = text.text_input(row.question, row.answer, placeholder=row.hint, key=f"answer{row.id}")
            ask = tick.checkbox("Ask me each time", row.ask_each_time, key=f"ask{row.id}")
            values[row.id] = (answer, ask)
    if st.form_submit_button("Save answers", type="primary"):
        for answer_id, (answer, ask) in values.items():
            bank.save_answer(answer_id, answer, ask)
        st.toast("Answers saved.")

with st.expander("Add a question"), st.form("add_question", clear_on_submit=True, border=False, enter_to_submit=False):
    topics = list(dict.fromkeys(row.topic for row in rows))
    question = st.text_input("Question")
    answer = st.text_area("Answer", height=90)
    topic = st.selectbox("Topic", [*topics, "Other"] if "Other" not in topics else topics, accept_new_options=True)
    ask = st.checkbox("Ask me each time")
    if st.form_submit_button("Add"):
        try:
            bank.add_question(topic or "Other", question, answer, ask)
            st.rerun()
        except ValueError as problem:
            st.error(str(problem))

with st.expander("Delete a question"):
    chosen = st.selectbox("Question", rows, index=None, format_func=lambda row: row.question)
    if st.button("Delete it and its answer", disabled=chosen is None):
        bank.delete_question(chosen.id)
        st.rerun()

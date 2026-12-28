"""screens/tracker.py: every job in one list. Add jobs, find them, see what needs doing, and apply."""

import streamlit as st

import config
from ai.client import AIError, dollars, has_api_key
from career.files import FileProblem
from jobs import finder, job_store, matching, tracker
from jobs.job_reader import AlreadySaved, add_job, add_many, split_posts
from screens.job_view import APPLY, STAGE_COLOURS, open_job, plain, show_job

state = st.session_state

SORTS = {
    "Newest first": lambda job: -job.id,
    "Best fit first": lambda job: (job.fit is None, -(job.fit or 0), -job.id),
    "Next step first": lambda job: (job.next_step_on is None, job.next_step_on or job.saved_on, -job.id),
}


# --- Adding jobs -----------------------------------------------------------------------

def show_add_forms() -> None:
    if not has_api_key():
        st.info("Reading a job needs your Claude API key. See the Home page.")
    mode = st.segmented_control("How many?", ["One job", "Several jobs"], default="One job", required=True,
                                label_visibility="collapsed")
    if mode == "One job":
        show_add_one()
    else:
        show_add_several()


def show_add_one() -> None:
    # A new key after each save gives an empty form. A failed try keeps what you pasted.
    turn = state.setdefault("job_form", 0)
    link = st.text_input("Link to the job", key=f"job_link{turn}", placeholder="https://")
    text = st.text_area("Job post", height=180, key=f"job_text{turn}",
                        placeholder="Open the job page, copy all of its text and paste it here")
    st.caption("For Hiring Cafe, Greenhouse, Lever and Ashby the link is enough. For other sites, such as LinkedIn, "
               "paste the text too.")

    def read(save_anyway: bool = False) -> None:
        try:
            with st.spinner("Reading the job post. This can take a minute..."):
                full_text = text
                if link.strip() and not text.strip():
                    post = finder.get_posts([link])[0]
                    if post.problem:
                        st.error(plain(post.problem))
                        return
                    full_text = post.text
                job_id = add_job(full_text, link, save_anyway=save_anyway)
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
        st.warning(plain(message))
        with st.container(horizontal=True):
            if st.button("Open the saved one", type="primary"):
                del state.repeat
                state.job_form = turn + 1
                open_job(repeat_id)
            if st.button("Save this one too"):
                read(save_anyway=True)
    elif st.button("Read this job", type="primary", disabled=not has_api_key()):
        read()


def show_add_several() -> None:
    if posts := state.get("found_posts"):
        show_found_posts(posts)
        return
    st.write("Paste either a list of links, one on each line, or the text of several job pages one after another. "
             "You check the list before anything is saved.")
    st.caption("Links work for Hiring Cafe, Greenhouse, Lever and Ashby. With text, Claude finds where each job "
               "starts. Put a job's link on the line above its text to keep it.")
    # Streamlit forgets a box's text while the box is off the page, so the paste is also kept in state.pasted.
    text = st.text_area("Job posts", state.get("pasted", ""), height=300, label_visibility="collapsed",
                        placeholder="https://...\nhttps://...")
    if st.button("Find the jobs", type="primary", disabled=not has_api_key()):
        state.pasted = text
        try:
            with st.spinner("Looking for where each job starts..."):
                links = finder.only_links(text)
                state.found_posts = finder.get_posts(links) if links else split_posts(text)
            st.rerun()
        except (AIError, FileProblem) as problem:
            st.error(str(problem))


def show_found_posts(posts) -> None:
    st.markdown(f"**Jobs found: {sum(post.is_job for post in posts)}**")
    st.write("Check that every job you pasted is here and holds one whole post. Untick any you don't want.")
    turn = state.setdefault("posts_turn", 0)
    chosen, waiting = [], []
    # Long leftovers are listed as well, because one of them could be a job that Claude overlooked.
    listed = [post for post in posts if post.is_job or len(post.text.split()) >= config.MIN_JOB_WORDS]
    for number, post in enumerate(listed):
        with st.container(border=True):
            if not post.is_job:
                st.caption("This doesn't look like a job. Tick it if it is one.")
            ticked = st.checkbox(plain(post.title), value=post.is_job, key=f"post{turn}_{number}")
            if post.problem:
                st.warning(plain(post.problem))
            if post.to_paste:
                post.text = st.text_area("Job post", post.text, key=f"post_text{turn}_{number}",
                                         placeholder="Paste the text of this job here")
            if ticked:
                (chosen if post.text.strip() else waiting).append(post)
            post.link = st.text_input("Link (optional)", post.link, key=f"post_link{turn}_{number}",
                                      placeholder="https://")
            if not post.to_paste:
                with st.expander(f"Text ({len(post.text.split())} words)"):
                    st.text(post.text)
    if waiting:
        st.caption(f"Still without text: {len(waiting)}. They stay here until you paste it.")
    if short := [post for post in posts if post not in listed]:
        with st.expander("Other lines, not part of any job"):
            st.text("\n\n".join(post.text for post in short))

    with st.container(horizontal=True):
        if st.button(f"Read and save {len(chosen)}", type="primary", disabled=not chosen):
            bar = st.progress(0.0, "Starting...")
            saved, left = add_many(chosen, on_progress=lambda n, post: bar.progress(
                n / len(chosen), f"Reading {n + 1} of {len(chosen)}: {plain(post.title)}"))
            state.posts_turn = turn + 1
            left += waiting
            state.batch_result = f"Jobs saved: {len(saved)}."
            if left:
                state.batch_result += f" Not saved yet: {len(left)}. The reasons are below."
                state.found_posts = left
            else:
                del state.found_posts
                state.pop("pasted", None)
            st.rerun()
        if st.button("Go back"):
            del state.found_posts
            st.rerun()


# --- What needs doing ------------------------------------------------------------------

def show_to_do(jobs) -> None:
    """Steps that can be done for many jobs at once, with the cost shown before anything is spent."""
    open_jobs = [job for job in jobs if job.is_open]
    unchecked = [job for job in open_jobs if not job.checked]
    clear = [job for job in unchecked if not job.warning]
    new = [job for job in open_jobs if job.checked and not job.matched]
    changed = [job for job in open_jobs if job.checked and job.matched and job.to_match]
    if not (unchecked or new or changed):
        return

    with st.container(border=True):
        if unchecked:
            text, button = st.columns([5, 2], vertical_alignment="center")
            text.write(f"**Details to check: {len(unchecked)}.** Open a job to correct what Claude read, or accept "
                       "them as they are.")
            with button, st.container(horizontal_alignment="right"):
                if clear and st.button(f"Accept {len(clear)}", key="accept_all",
                                       help="Leaves out jobs with a warning, which need a look first"):
                    job_store.confirm_details([job.id for job in clear])
                    st.rerun()
        match_row(changed, "Match may be out of date", "Your facts changed after these were matched. Only the affected "
                  "requirements are matched again.", "Update")
        match_row(new, "Ready to match", "Skills found is a free first look. Put aside jobs that don't "
                  "interest you first.", "Match")


def match_row(jobs, title: str, explanation: str, verb: str) -> None:
    if not jobs:
        return
    text, button = st.columns([5, 2], vertical_alignment="center")
    cost = matching.estimate([job.to_match for job in jobs])
    text.write(f"**{title}: {len(jobs)}.** {explanation} Roughly {dollars(cost)}.")
    with button, st.container(horizontal_alignment="right"):
        clicked = st.button(f"{verb} {len(jobs)}", key=f"do{verb}", type="primary", disabled=not has_api_key())
    if clicked:
        bar = st.progress(0.0, "Starting...")
        problem = matching.match_many([job.id for job in jobs], on_progress=lambda n: bar.progress(
            n / len(jobs), f"{n + 1} of {len(jobs)}: {plain(jobs[n].label)}"))
        if problem:
            state.match_problem = problem
        st.rerun()


# --- The list --------------------------------------------------------------------------

def show_list(jobs) -> None:
    counts = {"all": len(jobs), **{stage: sum(job.stage == stage for job in jobs) for stage in tracker.STAGE_NAMES}}
    stage = st.segmented_control(
        "Stage", list(counts), default="saved", required=True, label_visibility="collapsed", key="stage_filter",
        format_func=lambda s: f"{'All' if s == 'all' else tracker.STAGE_NAMES[s]} ({counts[s]})")
    a, b = st.columns([3, 1])
    search = a.text_input("Search", placeholder="Job title, company, place or note", label_visibility="collapsed")
    order = b.selectbox("Sort", list(SORTS), label_visibility="collapsed")

    shown = [job for job in jobs if stage in ("all", job.stage)
             and all(word in job.search_text for word in search.lower().split())]
    shown.sort(key=SORTS[order])
    if not shown:
        st.info("No jobs here." if not search else "No job matches that search.")
        return

    pages = (len(shown) - 1) // config.JOBS_PER_PAGE + 1
    # The key holds the filters, so a new search starts at page 1 again.
    page = st.pagination(pages, key=f"page{stage}{search}{order}") if pages > 1 else 1
    for job in shown[(page - 1) * config.JOBS_PER_PAGE:page * config.JOBS_PER_PAGE]:
        show_row(job)
    if pages > 1:
        st.caption(f"Page {page} of {pages}")


def show_row(job) -> None:
    with st.container(border=True):
        text, fit, buttons = st.columns([5, 2, 3], vertical_alignment="center")
        with text:
            st.text(job.label)
            facts = [job.location, f"Applied {job.applied_on:%d %b %Y}" if job.applied_on
                     else f"Added {job.saved_on:%d %b %Y}"]
            if job.cost:
                facts.append(f"Cost {dollars(job.cost)}")
            st.caption("  ·  ".join(plain(x) if x == job.location else x for x in facts if x))
            if job.next_step_on and job.stage not in ("rejected", "closed"):
                line = f"{plain(job.next_step)}: {job.next_step_on:%d %b}"
                st.caption(f":orange[**{line}**]" if job.is_due else line)
        with fit:
            show_fit(job)
        with buttons, st.container(horizontal=True, horizontal_alignment="right"):
            if st.button("Open", key=f"open{job.id}"):
                open_job(job.id)
            if job.is_open and st.button("Apply to this job", key=f"apply{job.id}", type="primary"):
                open_job(job.id, APPLY)


def show_fit(job) -> None:
    if not job.is_open:
        st.badge(tracker.STAGE_NAMES[job.stage], color=STAGE_COLOURS[job.stage])
        if job.fit is not None:
            st.caption(f"{job.fit}% fit when you applied")
        return
    if not job.checked:
        st.caption("Details to check")
    elif job.fit is not None:
        st.markdown(f"**{job.fit}%** fit")
        if job.to_match:
            st.caption(":orange[Not based on your newest facts]")
    elif job.matched:
        st.caption("Match to finish")
    if not job.matched and job.skills_asked:
        st.caption(f"Skills found: {job.skills_shown} of {job.skills_asked}",
                   help="How many of the tools and skills this post names are also named in your approved facts. "
                        "The app checks this itself, for free.")


# --- The page --------------------------------------------------------------------------

def show_tracker() -> None:
    st.title("Tracker")
    jobs = tracker.list_tracked()
    if done := state.pop("batch_result", None):
        st.success(done)
    if problem := state.pop("match_problem", None):
        st.error(plain(problem))

    with st.expander("Add jobs", icon=":material/add:", expanded=not jobs or bool(state.get("found_posts"))):
        show_add_forms()
    if jobs:
        show_to_do(jobs)
        show_list(jobs)

    if removed := job_store.list_jobs(removed=True):
        with st.expander(f"Removed jobs ({len(removed)})"):
            for job in removed:
                text, button = st.columns([5, 2], vertical_alignment="center")
                text.text(job.label)
                with button, st.container(horizontal_alignment="right"):
                    if st.button("Bring back", key=f"back{job.id}"):
                        job_store.bring_back(job.id)
                        st.rerun()


current = job_store.get_job(state.open_job) if state.get("open_job") else None
if current is None:
    show_tracker()
else:
    show_job(current)

"""screens/find_jobs.py: search several sites at once, tick the jobs you like and save them to the tracker."""

import streamlit as st

import config
from ai.client import dollars, has_api_key
from jobs import finder
from jobs.job_reader import add_many, same_link
from jobs.job_store import is_web_link
from jobs.sources import SITE_NAMES, SiteProblem
from screens.job_view import plain

state = st.session_state

st.title("Find jobs")
st.write("Searches Hiring Cafe and the job lists of companies you follow. Searching is free. Claude reads only the "
         "jobs you save.")


# --- What to search for ----------------------------------------------------------------

def show_search() -> None:
    last = finder.last_search()
    with st.form("search"):
        titles = st.multiselect("Job titles", list(dict.fromkeys([*last.titles, *config.SEARCH_TITLES])), last.titles,
                                accept_new_options=True, help="Type a title and press Enter to add it")
        cities = st.multiselect("Cities", list(config.CITIES), last.cities)
        a, b = st.columns(2)
        days = a.number_input("Posted in the last (days)", 1, 90, last.days)
        years = b.number_input("Asks for at most (years of experience)", 0, 30, last.max_years,
                               help="Hiring Cafe checks this. Companies' own lists don't say it, so check those "
                                    "posts yourself.")
        clicked = st.form_submit_button("Search", type="primary")
    if clicked:
        bar = st.progress(0.0, "Searching...")
        try:
            state.results = finder.search_jobs(finder.Search(titles, cities, int(days), int(years)),
                                               lambda n, total: bar.progress(n / total, f"Searching: {n} of {total}"))
        except SiteProblem as problem:
            bar.empty()
            st.error(plain(str(problem)))
            return
        state.picked = {}
        state.search_turn = state.get("search_turn", 0) + 1      # new keys, so no old tick is carried over
        state.pop("not_saved", None)
        st.rerun()


def show_companies() -> None:
    companies = finder.followed()
    with st.expander(f"Companies you follow ({len(companies)})"):
        st.write("Their own job lists are searched too. To add a company, open its careers page and copy the link. "
                 "It works if the link contains greenhouse.io, lever.co or ashbyhq.com.")
        with st.form("follow", clear_on_submit=True, border=False):
            a, b = st.columns([4, 1], vertical_alignment="bottom")
            link = a.text_input("Link to the company's job list", placeholder="https://jobs.lever.co/company")
            if b.form_submit_button("Add", width="stretch"):
                try:
                    st.success(f"You now follow {plain(finder.follow(link))}. It is included in your next search.")
                    companies = finder.followed()
                except SiteProblem as problem:
                    st.error(plain(str(problem)))
        gone = st.multiselect("Stop following", list(companies), format_func=lambda board: companies[board])
        if gone and st.button(f"Remove {len(gone)}"):
            finder.unfollow(gone)
            st.rerun()


def show_other_sites() -> None:
    with st.expander("LinkedIn, X and Naukri"):
        st.write("The app doesn't read these sites. LinkedIn doesn't allow programs to, and X charges for it. "
                 "These buttons open the search in your browser. When you find a job, look for the same one on the "
                 "company's own site, or copy its text into the Tracker.")
        with st.container(horizontal=True):
            for site, link in finder.links_to_other_sites(finder.last_search()).items():
                st.link_button(f"Search {site}", link)


# --- What was found --------------------------------------------------------------------

def show_results(results) -> None:
    if results.problems:
        with st.expander(f"Could not be searched: {len(results.problems)}", icon=":material/warning:"):
            for problem in results.problems:
                st.text(problem)
    saved = finder.saved_links()
    a, b = st.columns([3, 2], vertical_alignment="center")
    words = a.text_input("Filter", placeholder="Filter by title, company or place", label_visibility="collapsed")
    similar = b.toggle(f"Include {len(results.similar)} with other titles", disabled=not results.similar)
    jobs = results.listings + (results.similar if similar else [])
    shown = [job for job in jobs if all(word in f"{job.title} {job.company} {job.location}".lower()
                                        for word in words.lower().split())]
    st.markdown(f"**Jobs found: {len(shown)}**")
    st.caption("The closest titles come first, then the newest.")
    if not shown:
        st.info("Nothing here. Try more titles or cities, or more days.")
        return

    pages = (len(shown) - 1) // config.JOBS_PER_PAGE + 1
    page = st.pagination(pages, key=f"found{state.search_turn}{words}{similar}") if pages > 1 else 1
    for job in shown[(page - 1) * config.JOBS_PER_PAGE:page * config.JOBS_PER_PAGE]:
        show_listing(job, same_link(job.link) in saved)


def show_listing(job, is_saved: bool) -> None:
    with st.container(border=True):
        text, button = st.columns([6, 1], vertical_alignment="center")
        with text:
            key = f"pick{state.search_turn}{job.link}"
            # The ticks are kept in state.picked, because Streamlit forgets a checkbox that is on another page.
            ticked = st.checkbox(f"**{plain(job.title)}**, {plain(job.company)}", key=key, disabled=is_saved,
                                 value=job.link in state.picked)
            if ticked and not is_saved:
                state.picked[job.link] = job
            else:
                state.picked.pop(job.link, None)
            facts = [plain(job.location), f"Posted {job.posted:%d %b}" if job.posted else "", SITE_NAMES[job.site]]
            st.caption("  ·  ".join(fact for fact in facts if fact) + ("  ·  :green[In your tracker]" if is_saved else ""))
            if job.summary:
                st.caption(plain(job.summary[:300]))
        if is_web_link(job.link):
            button.link_button("Open", job.link)


def show_save() -> None:
    """The save button sits above the results, but is drawn after them, so that it counts the newest ticks."""
    picked = list(state.picked.values())
    if not picked:
        st.caption("Tick the jobs you want in your tracker.")
        return
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.write(f"**Ticked: {len(picked)}.** Claude reads each one when you save, for roughly "
                 f"{dollars(finder.estimate_saving(len(picked)))} in total.")
        clicked = st.button(f"Save {len(picked)} to the tracker", type="primary", disabled=not has_api_key())
    if not has_api_key():
        st.caption("Saving a job needs your Claude API key. See the Home page.")
    if clicked:
        bar = st.progress(0.0, "Getting the full posts...")
        posts = finder.get_posts(picked, lambda n, total: bar.progress(n / total, f"Getting the full posts: {n} of {total}"))
        ready = [post for post in posts if post.text]
        done, left = add_many(ready, on_progress=lambda n, post: bar.progress(
            n / len(ready), f"Reading {n + 1} of {len(ready)}: {plain(post.title)}"))
        state.saved_now = len(done)
        state.not_saved = [post for post in posts if not post.text] + left
        state.picked = {}
        state.search_turn += 1
        st.rerun()


show_search()
show_companies()
show_other_sites()

if (count := state.pop("saved_now", None)) is not None and count:
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.write(f":green[**Jobs saved: {count}.**] Check their details in the Tracker, then match them.")
        st.page_link("screens/tracker.py", label="Go to the Tracker", icon=":material/work:")
if left := state.get("not_saved"):
    with st.container(border=True):
        st.markdown(f"**Not saved: {len(left)}**")
        for post in left:
            st.write(f"{plain(post.title)}: {plain(post.problem)}")
            if is_web_link(post.link):
                st.link_button("Open the job", post.link, key=f"left{post.link}")

if state.get("results"):
    save_bar = st.container()
    show_results(state.results)
    with save_bar:
        show_save()

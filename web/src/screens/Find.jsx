// Search several sites at once, tick the jobs you like and save them to the tracker.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp, useData, useRemembered } from "../hooks.js";
import {
  Button,
  Chips,
  Dialog,
  Field,
  Loading,
  Note,
  OutLink,
  Problem,
  Tag,
  TagInput,
  VISA,
  VisaNote,
  VisaTag,
} from "../parts.jsx";
import { count, joined, money, shortDay } from "../words.js";
import Companies from "./Companies.jsx";

const AT_ONCE = 30; // results shown before "Show more"

export default function Find({ hasKey }) {
  const { data, problem } = useData("/find");
  const { tasks, startTask, forgetTask, say } = useApp();
  const [picked, setPicked] = useRemembered("find.picked", {}); // the ticked jobs, by link
  const [removing, setRemoving] = useState([]); // the jobs you are about to remove, while you pick a reason
  const [companiesOpen, setCompaniesOpen] = useState(false);
  const { act, problem: saveProblem } = useAction();
  if (!data)
    return (
      <div className="page">
        <h1>Find jobs</h1>
        <Loading problem={problem} />
      </div>
    );

  const results = tasks.search?.result;
  const saving = tasks["save-found"];
  const left = saving?.result?.left || [];
  const chosen = Object.values(picked);

  const save = () =>
    act(async () => {
      await startTask("/find/save", { listings: chosen }, (result) => {
        if (result.saved) say(`${count(result.saved, "job")} saved`, "Open the Tracker", () => go("tracker"));
      });
      setPicked({});
    });

  return (
    <div className="page">
      <div className="head">
        <h1>Find jobs</h1>
        <Button onClick={() => setCompaniesOpen(true)}>Companies you follow: {data.companies.length}</Button>
      </div>
      <SearchForm data={data} />

      {left.length > 0 && (
        <Note look="warn" action={<Button onClick={() => forgetTask("save-found")}>Hide</Button>}>
          <h3>Not saved: {left.length}</h3>
          {left.map((post) => (
            <p key={post.link || post.title}>
              <a href={/^https?:/.test(post.link) ? post.link : undefined} target="_blank" rel="noreferrer">
                {post.title}
              </a>
              : {post.problem}
            </p>
          ))}
        </Note>
      )}

      {results && (
        <Results
          key={results.listings[0]?.link}
          results={results}
          savedLinks={data.saved_links}
          picked={picked}
          setPicked={setPicked}
          removed={data.removed}
          onRemove={(job) => setRemoving([job])}
        />
      )}
      <Removed jobs={data.removed} />

      {chosen.length > 0 && (
        <div className="savebar">
          <div>
            <h3>{count(chosen.length, "job")} ticked</h3>
            <span className="dim small">
              Claude reads each one when you save. Roughly {money(chosen.length * data.cost_each)} in total.
            </span>
            <Problem text={saveProblem} />
          </div>
          <div className="buttons">
            <Button look="ghost" onClick={() => setPicked({})}>
              Untick all
            </Button>
            <Button onClick={() => setRemoving(chosen)}>Remove</Button>
            <Button look="main" disabled={!hasKey || saving?.running} onClick={save}>
              Save to the tracker
            </Button>
          </div>
        </div>
      )}
      {removing.length > 0 && (
        <RemoveJobs
          jobs={removing}
          reasons={data.reasons}
          onClose={() => setRemoving([])}
          onRemoved={() => {
            const gone = removing.map((job) => job.link);
            setPicked(Object.fromEntries(Object.entries(picked).filter(([link]) => !gone.includes(link))));
          }}
        />
      )}
      {companiesOpen && <Companies companies={data.companies} onClose={() => setCompaniesOpen(false)} />}
    </div>
  );
}

// --- What to search for ------------------------------------------------------------------------

function SearchForm({ data }) {
  const { tasks, startTask } = useApp();
  const { act, problem } = useAction();
  const [changed, setChanged] = useRemembered("find.search", {}); // only what differs from your last search
  const wanted = { ...data.search, ...changed };
  const set = (field) => (value) => setChanged({ ...changed, [field]: value });

  const searches = wanted.titles.length * wanted.cities.length;
  const tooMany = searches > data.max_searches;
  const search = (event) => {
    event.preventDefault();
    act(() => startTask("/find/search", { ...wanted, max_years: Number(wanted.max_years), days: Number(wanted.days) }));
  };

  return (
    <form className="search" onSubmit={search}>
      <TagInput
        label="Roles"
        values={wanted.titles}
        onChange={set("titles")}
        suggestions={data.titles}
        placeholder="Type a job title and press Enter"
      />
      <TagInput
        label="Places"
        values={wanted.cities}
        onChange={set("cities")}
        suggestions={data.places}
        placeholder="Type a city, a country or Remote, and press Enter"
      />
      <div className="search-end">
        <Field label="Posted in the last">
          <select value={wanted.days} onChange={(event) => set("days")(event.target.value)}>
            {[...new Set([1, 3, 7, 14, 30, 60, 90, Number(wanted.days)])]
              .sort((a, b) => a - b)
              .map((days) => (
                <option key={days} value={days}>
                  {count(days, "day")}
                </option>
              ))}
          </select>
        </Field>
        <Field label="Years of experience, at most">
          <input
            type="number"
            min="0"
            max="30"
            required
            value={wanted.max_years}
            onChange={(event) => set("max_years")(event.target.value)}
          />
        </Field>
        <Button look="main" type="submit" disabled={!searches || tooMany || tasks.search?.running}>
          {tasks.search?.running ? "Searching…" : "Search"}
        </Button>
      </div>
      {tooMany ? (
        <Problem
          text={`${wanted.titles.length} roles times ${wanted.cities.length} places is ${searches} searches, and the limit is ${data.max_searches}. Remove some.`}
        />
      ) : (
        <p className="dim small">
          Searches Hiring Cafe and the companies you follow. It’s free, because Claude isn’t used. Only Hiring Cafe
          checks the years. The more companies you follow, the longer it takes.
        </p>
      )}
      <Problem text={problem} />
      <details>
        <summary>LinkedIn, X and Naukri</summary>
        <p className="dim">
          The app doesn’t read these sites. The buttons open a search there in your browser. When you like a job, look
          for it on the company’s own site, or paste its text into the Tracker.
        </p>
        <div className="buttons">
          {Object.entries(data.other_sites).map(([site, link]) => (
            <OutLink key={site} to={link}>
              Search {site}
            </OutLink>
          ))}
        </div>
      </details>
    </form>
  );
}

// --- What was found ----------------------------------------------------------------------------

function Results({ results, savedLinks, picked, setPicked, removed, onRemove }) {
  const [words, setWords] = useState("");
  const [similar, setSimilar] = useState(false);
  const [visa, setVisa] = useState("all");
  const [limit, setLimit] = useState(AT_ONCE);

  const gone = new Set(removed.map((job) => job.same_link));
  const wanted = (jobs) => jobs.filter((job) => !gone.has(job.same_link));
  const others = wanted(results.similar);
  const titled = similar ? [...wanted(results.listings), ...others] : wanted(results.listings);
  const says = (job) => job.visa?.says || "nothing";
  const visaOptions = [["all", `All ${titled.length}`]];
  for (const [name, [, label]] of [...Object.entries(VISA), ["nothing", ["", "Visa not mentioned"]]]) {
    const number = titled.filter((job) => says(job) === name).length;
    if (number || visa === name) visaOptions.push([name, `${label} ${number}`]);
  }
  const all = titled.filter((job) => visa === "all" || says(job) === visa);
  const found = all.filter((job) =>
    words
      .toLowerCase()
      .split(/\s+/)
      .every((word) => `${job.title} ${job.company} ${job.location}`.toLowerCase().includes(word)),
  );
  const toggle = (job) => {
    const { [job.link]: had, ...others } = picked;
    setPicked(had ? others : { ...picked, [job.link]: job });
  };

  return (
    <section>
      <div className="head">
        <h2>{count(found.length, "job")} found</h2>
        <span className="dim small">Closest titles first, then the newest</span>
      </div>
      <div className="tools">
        <input
          type="search"
          aria-label="Filter the results"
          placeholder="Filter by title, company or place"
          value={words}
          onChange={(event) => setWords(event.target.value)}
        />
        {others.length > 0 && (
          <label className="check">
            <input type="checkbox" checked={similar} onChange={() => setSimilar(!similar)} /> Include {others.length}{" "}
            with other titles
          </label>
        )}
      </div>
      {visaOptions.length > 2 && <Chips label="Visa" options={visaOptions} value={visa} onChange={setVisa} />}
      {results.problems.length > 0 && (
        <details className="warn">
          <summary>{count(results.problems.length, "search", "searches")} didn’t work</summary>
          {results.problems.map((problem) => (
            <p key={problem} className="small">
              {problem}
            </p>
          ))}
        </details>
      )}
      {found.length === 0 && <p className="dim empty">Nothing here. Try more roles or places, or more days.</p>}
      {found.slice(0, limit).map((job) => {
        const saved = savedLinks.includes(job.same_link);
        return (
          <div className="result" key={job.link}>
            <label>
              <input
                type="checkbox"
                checked={saved || Boolean(picked[job.link])}
                disabled={saved}
                onChange={() => toggle(job)}
              />
              <span>
                <h3>{job.title}</h3>
                <span className="dim small clip">{joined([job.company, job.location])}</span>
                <span className="dim small">
                  {joined([job.posted && `Posted ${shortDay(job.posted)}`, job.site_name], " on ")}
                </span>
                {job.pay && <span className="small">Pay: {job.pay}</span>}
                {job.summary && <span className="small clip two">{job.summary}</span>}
                <VisaNote note={job.visa} />
              </span>
            </label>
            <div className="result-end">
              <VisaTag note={job.visa} />
              {saved && <Tag look="accent">In your tracker</Tag>}
              <OutLink to={job.link}>View post</OutLink>
              {!saved && (
                <Button look="ghost" aria-label={`Remove ${job.title}, ${job.company}`} onClick={() => onRemove(job)}>
                  Remove
                </Button>
              )}
            </div>
          </div>
        );
      })}
      {found.length > limit && <Button onClick={() => setLimit(limit + AT_ONCE)}>Show more</Button>}
    </section>
  );
}

// --- Jobs you don't want -------------------------------------------------------------------------

function RemoveJobs({ jobs, reasons, onClose, onRemoved }) {
  const { say, refresh } = useApp();
  const { act, problem, busy } = useAction();
  const remove = (reason) =>
    act(async () => {
      const { ids } = await send("/find/remove", { listings: jobs, reason });
      const undo = () => send("/find/bring-back", { ids }).then(refresh, (error) => say(error.message));
      onRemoved();
      onClose();
      say(`${count(jobs.length, "job")} removed`, "Undo", undo);
    });
  return (
    <Dialog title={jobs.length === 1 ? "Remove this job?" : `Remove ${jobs.length} jobs?`} onClose={onClose}>
      <p>
        {jobs.length === 1 ? joined([jobs[0].title, jobs[0].company]) : "All the jobs you ticked."}{" "}
        <span className="dim">
          Later searches will leave {jobs.length === 1 ? "it" : "them"} out. What is the reason?
        </span>
      </p>
      <div className="buttons">
        {reasons.map((reason) => (
          <Button key={reason} disabled={busy} onClick={() => remove(reason)}>
            {reason}
          </Button>
        ))}
      </div>
      <Problem text={problem} />
    </Dialog>
  );
}

function Removed({ jobs }) {
  const { act, problem, busy } = useAction();
  if (jobs.length === 0) return null;
  return (
    <details>
      <summary>Removed jobs ({jobs.length})</summary>
      <p className="dim small">Searches leave these out. A job you bring back shows up again in your next search.</p>
      <Problem text={problem} />
      {jobs.map((job) => (
        <div className="line" key={job.id}>
          <span>
            {job.title}{" "}
            <span className="dim small block">
              {joined([job.company, job.location])}. {job.reason}
            </span>
          </span>
          <Button
            look="ghost"
            disabled={busy}
            aria-label={`Bring back ${job.title}, ${job.company}`}
            onClick={() => act(() => send("/find/bring-back", { ids: [job.id] }), "Brought back")}
          >
            Bring back
          </Button>
        </div>
      ))}
    </details>
  );
}

// Every job in one list or on a board. Opening a job shows it over the whole screen (JobPage.jsx).
import { useState } from "react";
import { get, send } from "../api.js";
import { go, useAction, useApp, useData, useRemembered } from "../hooks.js";
import { Button, Chips, Fit, Icon, Loading, Note, Problem, Tag } from "../parts.jsx";
import { count, joined, longDay, money, shortDay } from "../words.js";
import AddJobs from "./AddJobs.jsx";
import JobPage from "./JobPage.jsx";

const AT_ONCE = 50; // jobs shown before "Show more"

const byFit = (a, b) => (b.fit ?? -1) - (a.fit ?? -1) || b.id - a.id;
const byNew = (a, b) => b.id - a.id;
const byNextStep = (a, b) => (a.next_step_on || "9999").localeCompare(b.next_step_on || "9999") || b.id - a.id;
const SORTS = { new: ["Newest", byNew], fit: ["Best fit", byFit], next: ["Next step", byNextStep] };

export default function Tracker({ address, hasKey }) {
  const [openId, tab] = [Number(address[0]) || null, address[1]];
  const { data, problem } = useData("/jobs");
  const { say, refresh } = useApp();
  const [adding, setAdding] = useState(false);
  const [mode, setMode] = useRemembered("tracker.mode", "list");
  const [words, setWords] = useRemembered("tracker.words", "");
  const [sort, setSort] = useRemembered("tracker.sort", "new");

  if (!data)
    return (
      <div className="page">
        <h1>Tracker</h1>
        <Loading problem={problem} />
      </div>
    );

  const found = data.jobs
    .filter((job) =>
      words
        .toLowerCase()
        .split(/\s+/)
        .every((word) => job.search_text.includes(word)),
    )
    .sort(SORTS[sort][1]);

  // Move a job to another stage, with a way back.
  async function move(id, stage) {
    try {
      const before = await get(`/jobs/${id}`);
      if (before.stage === stage) return;
      if (!before.applied_on && !["saved", "closed"].includes(stage)) {
        go(`tracker/${id}/apply`);
        say("Record the application first");
        return;
      }
      await send(`/jobs/${id}/stage`, { stage });
      refresh();
      say(`Moved to ${data.stages[stage]}`, "Undo", async () => {
        await send(`/jobs/${id}/stage`, { stage: before.stage });
        const { next_step, next_step_on, notes } = before;
        await send(`/jobs/${id}/plan`, { next_step, next_step_on, notes });
        refresh();
      });
    } catch (error) {
      say(error.message);
    }
  }

  return (
    <div className="tracker">
      {/* The list stays where it was behind the open job, so you don't lose your place. */}
      <div className="list" inert={Boolean(openId)}>
        <div className={mode === "board" ? "page wide" : "page"}>
          <div className="head">
            <h1>Tracker</h1>
            <Button look="main" onClick={() => setAdding(true)}>
              <Icon name="plus" />
              Add jobs
            </Button>
          </div>

          {data.jobs.length === 0 ? (
            <div className="start">
              <h2>No jobs yet</h2>
              <p>Search for jobs, or add ones you found yourself with a link or their text.</p>
              <div className="buttons">
                <Button look="main" onClick={() => go("find")}>
                  Find jobs
                </Button>
                <Button onClick={() => setAdding(true)}>Add jobs</Button>
              </div>
            </div>
          ) : (
            <>
              <ToDo data={data} hasKey={hasKey} />
              <div className="tools">
                <input
                  type="search"
                  aria-label="Search jobs"
                  placeholder="Search by title, company, place or note"
                  value={words}
                  onChange={(event) => setWords(event.target.value)}
                />
                <select aria-label="Sort" value={sort} onChange={(event) => setSort(event.target.value)}>
                  {Object.entries(SORTS).map(([name, [label]]) => (
                    <option key={name} value={name}>
                      {label}
                    </option>
                  ))}
                </select>
                <div className="switch" role="group" aria-label="View">
                  {["list", "board"].map((name) => (
                    <button
                      type="button"
                      key={name}
                      className={mode === name ? "on" : ""}
                      aria-pressed={mode === name}
                      onClick={() => {
                        setMode(name);
                        go("tracker");
                      }}
                    >
                      {name === "list" ? "List" : "Board"}
                    </button>
                  ))}
                </div>
              </div>
              {mode === "list" ? (
                <List jobs={found} stages={data.stages} searching={words !== ""} />
              ) : (
                <Board jobs={found} stages={data.stages} onMove={move} />
              )}
            </>
          )}
          <Removed jobs={data.removed} />
        </div>
      </div>
      {openId && <JobPage key={openId} id={openId} tab={tab} stages={data.stages} onMove={move} hasKey={hasKey} />}
      {adding && <AddJobs onClose={() => setAdding(false)} hasKey={hasKey} />}
    </div>
  );
}

// --- What can be done for many jobs at once -------------------------------------------------------

function ToDo({ data, hasKey }) {
  const { startTask, tasks } = useApp();
  const { act, problem, busy } = useAction();
  const matching = tasks.match?.running;
  const unchecked = data.jobs.filter((job) => job.is_open && !job.checked).length;
  const { to_accept: accept, to_match: fresh, to_update: old } = data;
  const match = (group) => () => act(() => startTask("/jobs/match", { ids: group.ids }));

  return (
    <>
      <Problem text={problem} />
      {unchecked > 0 && (
        <Note
          action={
            accept.length > 0 && (
              <Button
                disabled={busy}
                title="Jobs with a warning are left out. They need a look first"
                onClick={() => act(() => send("/jobs/accept", { ids: accept }), "Details accepted")}
              >
                Accept {accept.length}
              </Button>
            )
          }
        >
          <b>{count(unchecked, "job")} with details to check.</b> Open one to correct what Claude read, or accept them
          as they are.
        </Note>
      )}
      {old.ids.length > 0 && (
        <Note
          look="warn"
          action={
            <Button disabled={!hasKey || matching} onClick={match(old)}>
              Update, about {money(old.cost)}
            </Button>
          }
        >
          <b>{old.ids.length === 1 ? "1 match is" : `${old.ids.length} matches are`} older than your facts.</b> Only the
          affected requirements are matched again.
        </Note>
      )}
      {fresh.ids.length > 0 && (
        <Note
          action={
            <Button look="main" disabled={!hasKey || matching} onClick={match(fresh)}>
              Match {fresh.ids.length}, about {money(fresh.cost)}
            </Button>
          }
        >
          <b>{count(fresh.ids.length, "job")} ready to match with your facts.</b> Put aside the ones you don’t want
          first.
        </Note>
      )}
    </>
  );
}

// --- The list and the board --------------------------------------------------------------------------

function List({ jobs, stages, searching }) {
  const [stage, setStage] = useRemembered("tracker.stage", "saved");
  const [limit, setLimit] = useState(AT_ONCE);
  const inStage = (name) => jobs.filter((job) => name === "all" || job.stage === name);
  const shown = inStage(stage);
  const options = [["all", "All"], ...Object.entries(stages)].map(([name, words]) => [
    name,
    `${words} ${inStage(name).length}`,
  ]);

  return (
    <section>
      <Chips label="Stage" options={options} value={stage} onChange={setStage} />
      {shown.length === 0 && (
        <p className="dim empty">{searching ? "No job here matches that search." : "No jobs at this stage."}</p>
      )}
      {shown.slice(0, limit).map((job) => (
        <div key={job.id} className="row">
          <div>
            <h3>
              <button type="button" className="cover" onClick={() => go(`tracker/${job.id}`)}>
                {job.title || job.label}
              </button>
            </h3>
            <span className="dim small">{joined([job.company, job.location])}</span>
            <span className="dim small block">
              {job.applied_on ? `Applied ${longDay(job.applied_on)}` : `Added ${longDay(job.saved_on)}`}
              {job.next_step_on && (
                <>
                  .{" "}
                  <span className={job.is_due ? "due" : ""}>
                    {job.next_step}, {shortDay(job.next_step_on)}
                  </span>
                </>
              )}
            </span>
          </div>
          <Fit job={job} />
          <div className="go">
            {job.is_open ? (
              <Button onClick={() => go(`tracker/${job.id}/apply`)}>Apply to this job</Button>
            ) : (
              <Tag look="accent">{stages[job.stage]}</Tag>
            )}
          </div>
        </div>
      ))}
      {shown.length > limit && <Button onClick={() => setLimit(limit + AT_ONCE)}>Show more</Button>}
    </section>
  );
}

function Board({ jobs, stages, onMove }) {
  const [over, setOver] = useState(null); // the column a card is being held above
  return (
    <div className="board">
      {Object.entries(stages)
        .filter(([stage]) => stage !== "closed")
        .map(([stage, words]) => {
          const cards = jobs.filter((job) => job.stage === stage);
          return (
            <section
              key={stage}
              className={over === stage ? "column over" : "column"}
              onDragOver={(event) => {
                event.preventDefault();
                setOver(stage);
              }}
              onDragLeave={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget)) setOver(null);
              }}
              onDrop={(event) => {
                event.preventDefault();
                setOver(null);
                const id = Number(event.dataTransfer.getData("text/plain"));
                if (id) onMove(id, stage);
              }}
            >
              <h3>
                {words}
                <span className="dim">{cards.length}</span>
              </h3>
              {cards.slice(0, AT_ONCE).map((job) => (
                <article
                  key={job.id}
                  className="card"
                  draggable
                  onDragStart={(event) => event.dataTransfer.setData("text/plain", String(job.id))}
                >
                  <div>
                    <h3>
                      <button type="button" className="cover" onClick={() => go(`tracker/${job.id}`)}>
                        {job.title || job.label}
                      </button>
                    </h3>
                    <span className="dim small">{job.company}</span>
                  </div>
                  <Fit job={job} />
                  {job.next_step_on && (
                    <span className={job.is_due ? "small due" : "small"}>
                      {job.next_step}, {shortDay(job.next_step_on)}
                    </span>
                  )}
                </article>
              ))}
              {cards.length > AT_ONCE && <p className="dim small">And {cards.length - AT_ONCE} more. See the list.</p>}
            </section>
          );
        })}
    </div>
  );
}

function Removed({ jobs }) {
  const { act, problem } = useAction();
  if (!jobs.length) return null;
  return (
    <details>
      <summary>Removed jobs ({jobs.length})</summary>
      <Problem text={problem} />
      {jobs.map((job) => (
        <div className="line" key={job.id}>
          <span>{job.label}</span>
          <Button onClick={() => act(() => send(`/jobs/${job.id}/bring-back`))}>Bring back</Button>
        </div>
      ))}
    </details>
  );
}

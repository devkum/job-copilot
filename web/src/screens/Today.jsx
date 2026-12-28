// The first screen: numbers, what needs you next, and the best jobs to apply to.
import { go, useData } from "../hooks.js";
import { Button, Fit, Loading, Tag } from "../parts.jsx";
import { count, joined, shortDay } from "../words.js";

export default function Today() {
  const { data, problem } = useData("/today");
  if (!data)
    return (
      <div className="page">
        <h1>Today</h1>
        <Loading problem={problem} />
      </div>
    );

  // Things without a date: [how many, what, why, button, where it leads]
  const jobs = [
    [
      data.to_check,
      `Check the details of ${count(data.to_check, "new job")}`,
      "Correct what Claude read, or accept it",
      "Check",
      "tracker",
    ],
    [
      data.outdated,
      `Update ${count(data.outdated, "match", "matches")}`,
      "Your facts changed after these were matched",
      "Update",
      "tracker",
    ],
    [
      data.changes,
      `Decide on ${count(data.changes, "resume change")}`,
      "Your newer resume differs from your facts",
      "Decide",
      "facts",
    ],
    [
      data.draft_facts,
      `Check ${count(data.draft_facts, "draft fact")}`,
      "Only approved facts are used",
      "Check",
      "facts",
    ],
    [
      data.unanswered,
      `Answer ${count(data.unanswered, "application question")}`,
      "Forms ask these again and again",
      "Answer",
      "answers",
    ],
    [
      data.facts && !data.numbers.Tracked,
      "Add your first jobs",
      "Search for them, or paste a link",
      "Find jobs",
      "find",
    ],
  ].filter(([number]) => number);

  return (
    <div className="page">
      <div className="head">
        <h1>Today</h1>
      </div>

      {data.numbers.Tracked > 0 && (
        <div className="numbers">
          {Object.entries(data.numbers).map(([name, number]) => (
            <div key={name}>
              <strong>{number}</strong>
              <span className="dim small">{name}</span>
            </div>
          ))}
        </div>
      )}

      {data.facts === 0 && (
        <section className="start">
          <h2>Start with your resume</h2>
          <p>
            Claude sorts it into separate facts, with the wording copied exactly. Nothing counts until you approve it.
          </p>
          <Button look="main" onClick={() => go("resume")}>
            Add my resume
          </Button>
        </section>
      )}

      {(data.planned.length > 0 || jobs.length > 0) && <h2>What’s next</h2>}
      {data.planned.slice(0, 8).map((job) => (
        <div className="todo" key={job.id}>
          <span className="when">
            {job.is_due ? <Tag look="warn">{shortDay(job.next_step_on)}</Tag> : shortDay(job.next_step_on)}
          </span>
          <div>
            <h3>{job.next_step}</h3>
            <span className="dim small">{job.label}</span>
          </div>
          <Button onClick={() => go(`tracker/${job.id}`)}>Open</Button>
        </div>
      ))}
      {data.planned.length > 8 && (
        <p className="dim small">And {data.planned.length - 8} more. Sort the Tracker by next step to see them all.</p>
      )}
      {jobs.map(([, what, why, button, address]) => (
        <div className="todo" key={what}>
          <span className="when">Any time</span>
          <div>
            <h3>{what}</h3>
            <span className="dim small">{why}</span>
          </div>
          <Button onClick={() => go(address)}>{button}</Button>
        </div>
      ))}

      {data.best.length > 0 && (
        <section>
          <h2>Best fits to apply to</h2>
          {data.best.map((job) => (
            <div className="row" key={job.id}>
              <div>
                <h3>
                  <button type="button" className="cover" onClick={() => go(`tracker/${job.id}`)}>
                    {job.title || job.label}
                  </button>
                </h3>
                <span className="dim small">{joined([job.company, job.location])}</span>
              </div>
              <Fit job={job} />
              <div className="go">
                <Button onClick={() => go(`tracker/${job.id}/apply`)}>Apply to this job</Button>
              </div>
            </div>
          ))}
        </section>
      )}

      <section>
        <h2>Backup</h2>
        <p className="dim">
          Everything is stored only on this PC, in the app’s data folder. Download a copy now and then, and keep it
          somewhere private.
        </p>
        <a className="button" href="/api/backup" download>
          Download a backup
        </a>
      </section>
    </div>
  );
}

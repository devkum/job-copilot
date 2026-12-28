// The first screen: what to do next, where your jobs stand, interviews, and the best jobs to apply to.
import { go, remember, useData } from "../hooks.js";
import { Button, Fit, Icon, Loading, Tag } from "../parts.jsx";
import { count, joined, shortDay } from "../words.js";

export default function Home() {
  const { data, problem } = useData("/home");
  if (!data)
    return (
      <div className="page">
        <h1>Home</h1>
        <Loading problem={problem} />
      </div>
    );

  // What to do, the most urgent first: [when, what, why, button, where it leads]
  const planned = data.planned.map((job) => [
    <When job={job} />,
    job.next_step,
    job.label,
    "Open",
    `tracker/${job.id}`,
  ]);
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
    [data.facts && !data.tracked, "Add your first jobs", "Search for them, or paste a link", "Find jobs", "find"],
  ]
    .filter(([number]) => number)
    .map(([, ...rest]) => ["Any time", ...rest]);
  const due = data.planned.filter((job) => job.is_due).length;
  const [first, ...others] = [...planned.slice(0, due), ...jobs, ...planned.slice(due)];
  const interviews = data.planned.filter((job) => job.stage === "interview");

  return (
    <div className="page">
      <h1>Home</h1>

      {data.facts === 0 ? (
        <section className="box next">
          <h2>Start with your resume</h2>
          <p>
            Claude sorts it into separate facts, with the wording copied exactly. Nothing counts until you approve it.
          </p>
          <Button look="main" onClick={() => go("resume")}>
            Add my resume
          </Button>
        </section>
      ) : (
        first && (
          <section className="box next">
            <span className="group-title">Do this next</span>
            <div className="head">
              <div>
                <h2>{first[1]}</h2>
                <p className="dim">{first[2]}</p>
              </div>
              <Button look="main" onClick={() => go(first[4])}>
                {first[3]}
              </Button>
            </div>
          </section>
        )
      )}

      {data.tracked > 0 && <Pipeline stages={data.stages} />}

      <div className="columns">
        {others.length > 0 && (
          <section className="box">
            <h2>After that</h2>
            {others.slice(0, 8).map(([when, what, why, button, address]) => (
              <div className="todo" key={address + what}>
                <div>
                  <h3>{what}</h3>
                  <span className="dim small">
                    {when !== "Any time" && <>{when} </>}
                    {why}
                  </span>
                </div>
                <Button onClick={() => go(address)}>{button}</Button>
              </div>
            ))}
            {others.length > 8 && (
              <p className="dim small">And {others.length - 8} more. Sort the Tracker by next step to see them all.</p>
            )}
          </section>
        )}
        {(interviews.length > 0 || data.best.length > 0) && (
          <div className="stack">
            {interviews.length > 0 && (
              <section className="box">
                <h2>Upcoming interviews</h2>
                {interviews.slice(0, 5).map((job) => (
                  <JobLine key={job.id} job={job}>
                    <span className="small">
                      <When job={job} /> {job.next_step}
                    </span>
                  </JobLine>
                ))}
              </section>
            )}
            {data.best.length > 0 && (
              <section className="box">
                <h2>Top matches</h2>
                {data.best.map((job) => (
                  <JobLine key={job.id} job={job}>
                    <Fit job={job} />
                  </JobLine>
                ))}
              </section>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

const When = ({ job }) =>
  job.is_due ? <Tag look="warn">{shortDay(job.next_step_on)}</Tag> : <b>{shortDay(job.next_step_on)}</b>;

function JobLine({ job, children }) {
  return (
    <div className="row short">
      <div>
        <h3>
          <button type="button" className="cover" onClick={() => go(`tracker/${job.id}`)}>
            {job.title || job.label}
          </button>
        </h3>
        <span className="dim small">{joined([job.company, job.location])}</span>
      </div>
      {children}
    </div>
  );
}

// How many jobs are at each stage. A click opens the Tracker at that stage.
function Pipeline({ stages }) {
  const open = (stage) => {
    remember("tracker.stage", stage);
    remember("tracker.mode", "list");
    remember("tracker.words", "");
    go("tracker");
  };
  return (
    <section className="box">
      <h2>Your applications</h2>
      <div className="pipeline">
        {stages.map(({ stage, name, number }) => (
          <button type="button" key={stage} className={number ? "" : "none"} onClick={() => open(stage)}>
            <strong>{number}</strong>
            <span className="dim small">{name}</span>
            <Icon name="next" />
          </button>
        ))}
      </div>
    </section>
  );
}

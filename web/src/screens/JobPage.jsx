// One job on the whole screen. The six steps along the top show how far you are, and each opens a file of its own.
import { go, useData } from "../hooks.js";
import { Button, Icon, Loading, Note, OutLink, Ring, Tag, VisaNote, VisaTag } from "../parts.jsx";
import { joined } from "../words.js";
import Application from "./JobApplication.jsx";
import Apply from "./JobApply.jsx";
import Details from "./JobDetails.jsx";
import Match from "./JobMatch.jsx";

// Which step shows the post on the left, so you can compare, and which shows the fit on the right.
const WITH_POST = ["details", "match"];
const WITH_FIT = ["post", "apply", "application"];
const BODIES = { post: Post, details: Details, match: Match, apply: Apply, application: Application };

export default function JobPage({ id, tab, stages, onMove, hasKey }) {
  const { data: job, problem } = useData(`/jobs/${id}`);
  if (!job)
    return (
      <div className="job">
        <Loading problem={problem} />
        <div>
          <Button onClick={() => go("tracker")}>Back to the Tracker</Button>
        </div>
      </div>
    );

  const applied = Boolean(job.applied_on);
  const locked = applied && "Locked, because you applied";
  // [address, name, done, why it can't be opened]
  const steps = [
    ["post", "Job added", true],
    ["details", "Check details", job.checked, locked],
    ["match", "Match", Boolean(job.fit) && (applied || job.to_match === 0)],
    ["tailor", "Tailor resume", false, "This step is being built next"],
    ["apply", "Apply", applied, locked],
    ["application", "Track", applied && job.stage !== "applied", !applied && "Opens once you have applied"],
  ];
  const first = applied ? "application" : job.checked ? "match" : "details";
  const open = steps.some(([name, , , closed]) => name === tab && !closed) ? tab : first;
  const Body = BODIES[open];

  return (
    // The key makes every step start at the top.
    <div className="job" key={open}>
      <header className="job-head">
        <button type="button" className="crumb" onClick={() => go("tracker")}>
          <Icon name="back" /> Tracker
        </button>
        <div className="head">
          <div>
            <h1>{job.title || "Untitled job"}</h1>
            <p className="dim">{joined([job.company, job.location, job.employment_type, job.salary])}</p>
          </div>
          <div className="buttons">
            <Tag look={applied ? "accent" : ""}>{job.stage_name}</Tag>
            <VisaTag note={job.visa} />
            <OutLink to={job.url}>Open the job page</OutLink>
          </div>
        </div>
        <Steps steps={steps} open={open} onOpen={(name) => go(`tracker/${id}/${name}`)} />
      </header>

      <div
        className={`job-body ${WITH_POST.includes(open) ? "with-post" : ""} ${WITH_FIT.includes(open) ? "with-fit" : ""}`}
      >
        {WITH_POST.includes(open) && (
          <aside className="box post-side" aria-label="The job post">
            <h2>Job post</h2>
            <p className="original small">{job.text}</p>
          </aside>
        )}
        <section className="box">
          {job.warning && <Note look="warn">{job.warning}</Note>}
          <Body job={job} stages={stages} onMove={onMove} hasKey={hasKey} />
        </section>
        {WITH_FIT.includes(open) && (
          <aside className="stack">
            <section className="box">
              <h2>{applied ? "Fit when you applied" : "Fit"}</h2>
              {job.fit ? (
                <Ring percent={job.fit.percent} levels={job.requirements.map((one) => one.level)} />
              ) : (
                <p className="dim">Not matched with your facts yet.</p>
              )}
            </section>
            {job.visa && (
              <section className="box">
                <h2>Visa</h2>
                <VisaNote note={job.visa} />
              </section>
            )}
          </aside>
        )}
      </div>
    </div>
  );
}

function Steps({ steps, open, onOpen }) {
  return (
    <ol className="steps">
      {steps.map(([name, words, done, closed], index) => (
        <li
          key={name}
          className={`${done ? "done" : ""} ${name === open ? "on" : ""}`}
          // On a phone the steps don't all fit, so move the open one into view.
          ref={(item) => name === open && item?.scrollIntoView({ block: "nearest", inline: "center" })}
        >
          <button
            type="button"
            disabled={Boolean(closed)}
            title={closed || undefined}
            aria-current={name === open ? "step" : undefined}
            onClick={() => onOpen(name)}
          >
            <i>{done ? <Icon name="ok" /> : index + 1}</i>
            {words}
          </button>
        </li>
      ))}
    </ol>
  );
}

function Post({ job }) {
  return (
    <>
      <h2>Job post</h2>
      <p className="dim">
        The full text as it was when you saved it, even if the employer changes or removes the post.
      </p>
      <p className="original">{job.text}</p>
      {!job.applied_on && (
        <div>
          <Button look="main" onClick={() => go(`tracker/${job.id}/${job.checked ? "match" : "details"}`)}>
            Next step
          </Button>
        </div>
      )}
    </>
  );
}

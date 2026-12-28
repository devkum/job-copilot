// One job, in the panel on the right of the tracker. Each tab is a file of its own.
import { go, useData } from "../hooks.js";
import { Button, Icon, Loading, Note, OutLink, Tabs, Tag, VisaNote, VisaTag } from "../parts.jsx";
import { joined } from "../words.js";
import Application from "./JobApplication.jsx";
import Apply from "./JobApply.jsx";
import Details from "./JobDetails.jsx";
import Match from "./JobMatch.jsx";

export default function JobPanel({ id, tab, stages, onMove, hasKey }) {
  const { data: job, problem } = useData(`/jobs/${id}`);
  const close = () => go("tracker");
  if (!job)
    return (
      <aside className="panel">
        <div className="panel-body">
          <Loading problem={problem} />
          <Button onClick={close}>Close</Button>
        </div>
      </aside>
    );

  const tabs = job.applied_on
    ? [
        ["application", "Application"],
        ["match", "Match"],
        ["post", "Post"],
      ]
    : [
        ["match", "Match"],
        ["details", "Details"],
        ["apply", "Apply"],
        ["post", "Post"],
      ];
  const first = !job.applied_on && !job.checked ? "details" : tabs[0][0];
  const open = tabs.some(([name]) => name === tab) ? tab : first;
  const Body = { application: Application, match: Match, details: Details, apply: Apply, post: Post }[open];

  return (
    // The key makes every tab start at the top.
    <aside className="panel" key={open} aria-label={job.label}>
      <div className="panel-head">
        <div className="panel-top">
          <Tag look={job.applied_on ? "blue" : ""}>{job.stage_name}</Tag>
          <button type="button" className="x" aria-label="Close" onClick={close}>
            <Icon name="x" />
          </button>
        </div>
        <h2>{job.title || "Untitled job"}</h2>
        <p className="dim">{joined([job.company, job.location])}</p>
        <Tabs options={tabs} value={open} onChange={(name) => go(`tracker/${id}/${name}`)} />
      </div>
      <div className="panel-body">
        {job.warning && <Note look="warn">{job.warning}</Note>}
        {job.visa && !job.applied_on && (
          <div className="stack">
            <div>
              <VisaTag note={job.visa} />
            </div>
            <VisaNote note={job.visa} />
          </div>
        )}
        <Body job={job} stages={stages} onMove={onMove} hasKey={hasKey} />
      </div>
    </aside>
  );
}

function Post({ job }) {
  return (
    <>
      <p className="dim">
        The full text as it was when you saved it, even if the employer changes or removes the post.
      </p>
      <div>
        <OutLink to={job.url}>Open the job page</OutLink>
      </div>
      <p className="original">{job.text}</p>
    </>
  );
}

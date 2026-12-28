// The Details tab of a job: correct what Claude read from the post.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp } from "../hooks.js";
import { Button, Field, Note, Problem } from "../parts.jsx";
import { IMPORTANCE, capital } from "../words.js";

const DETAILS = {
  title: "Job title",
  company: "Company",
  location: "Location",
  employment_type: "Employment type",
  seniority: "Seniority",
  salary: "Salary",
  experience_needed: "Experience asked for",
  education: "Education asked for",
  url: "Link",
};

export default function Details({ job, onMove }) {
  // Only what you changed is kept here. Everything else comes from the saved job.
  const [details, setDetails] = useState({});
  const [rows, setRows] = useState({});
  const { act, problem, busy } = useAction();
  const requirements = job.requirements.map((one) => ({ remove: false, ...one, ...rows[one.id] }));
  const change = (id, fields) => setRows({ ...rows, [id]: { ...rows[id], ...fields } });

  const save = async (event) => {
    event.preventDefault();
    const all = Object.fromEntries(Object.keys(DETAILS).map((name) => [name, details[name] ?? job[name]]));
    const changed = Object.fromEntries(
      requirements.map(({ id, wording, importance, kind, remove }) => [id, { wording, importance, kind, remove }]),
    );
    if (await act(() => send(`/jobs/${job.id}/details`, { details: all, requirements: changed }), "Details saved")) {
      setDetails({});
      setRows({});
      if (!job.checked) go(`tracker/${job.id}/match`);
    }
  };

  return (
    <>
      {!job.checked && (
        <Note>
          Check what Claude read, correct anything that is wrong, then save. After that you can match the job.
        </Note>
      )}
      <form className="stack" onSubmit={save}>
        <div className="grid">
          {Object.entries(DETAILS).map(([name, label]) => (
            <Field key={name} label={label} wide={name === "url" || name === "title"}>
              <input
                value={details[name] ?? job[name]}
                onChange={(event) => setDetails({ ...details, [name]: event.target.value })}
              />
            </Field>
          ))}
        </div>
        <h3>Requirements</h3>
        <p className="dim small">Must-haves count three times as much as nice-to-haves in the score.</p>
        {requirements.map((one) => (
          <div className={one.remove ? "requirement-edit removed" : "requirement-edit"} key={one.id}>
            <textarea
              rows="2"
              aria-label="Requirement"
              value={one.wording}
              disabled={one.remove}
              onChange={(event) => change(one.id, { wording: event.target.value })}
            />
            <KindAndImportance job={job} value={one} onChange={(fields) => change(one.id, fields)} />
            <Button look="ghost" onClick={() => change(one.id, { remove: !one.remove })}>
              {one.remove ? "Keep" : "Remove"}
            </Button>
            {one.warning && <p className="small second-look">{one.warning}</p>}
          </div>
        ))}
        <Problem text={problem} />
        <div className="savebar in-panel">
          <Button look="main" type="submit" disabled={busy}>
            {job.checked ? "Save details" : "Details are right, save"}
          </Button>
        </div>
      </form>
      <AddRequirement job={job} />
      <div className="buttons">
        {job.stage === "saved" && (
          <Button look="ghost" onClick={() => onMove(job.id, "closed")}>
            Not pursuing
          </Button>
        )}
        <RemoveButton job={job} />
      </div>
    </>
  );
}

function KindAndImportance({ job, value, onChange }) {
  return (
    <>
      <select
        aria-label="Importance"
        value={value.importance}
        onChange={(event) => onChange({ importance: event.target.value })}
      >
        {job.importances.map((name) => (
          <option key={name} value={name}>
            {IMPORTANCE[name]}
          </option>
        ))}
      </select>
      <select aria-label="Type" value={value.kind} onChange={(event) => onChange({ kind: event.target.value })}>
        {job.kinds.map((name) => (
          <option key={name} value={name}>
            {capital(name)}
          </option>
        ))}
      </select>
    </>
  );
}

function AddRequirement({ job }) {
  const empty = { wording: "", importance: "must", kind: "technical" };
  const [one, setOne] = useState(empty);
  const { act, problem, busy } = useAction();
  const add = async (event) => {
    event.preventDefault();
    if (await act(() => send(`/jobs/${job.id}/requirements`, one), "Requirement added")) setOne(empty);
  };
  return (
    <details>
      <summary>Add a requirement Claude missed</summary>
      <form className="requirement-edit" onSubmit={add}>
        <textarea
          rows="2"
          aria-label="New requirement"
          value={one.wording}
          onChange={(event) => setOne({ ...one, wording: event.target.value })}
        />
        <KindAndImportance job={job} value={one} onChange={(fields) => setOne({ ...one, ...fields })} />
        <Button type="submit" disabled={busy}>
          Add
        </Button>
      </form>
      <Problem text={problem} />
    </details>
  );
}

export function RemoveButton({ job }) {
  const { say, refresh } = useApp();
  const remove = async () => {
    try {
      await send(`/jobs/${job.id}/remove`);
      go("tracker");
      refresh();
      say("Job removed. You can bring it back at the bottom of the Tracker");
    } catch (error) {
      say(error.message);
    }
  };
  return (
    <Button look="ghost" onClick={remove}>
      Remove this job
    </Button>
  );
}

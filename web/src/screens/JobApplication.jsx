// The Track step of a job you applied to: where it stands, the next step, and what you sent.
import { useState } from "react";
import { send } from "../api.js";
import { useAction } from "../hooks.js";
import { Button, Field, Note, OutLink, Problem } from "../parts.jsx";
import { longDay } from "../words.js";
import { RemoveButton } from "./JobDetails.jsx";

export default function Application({ job, stages, onMove }) {
  const { act, problem } = useAction();
  const [undoing, setUndoing] = useState(false);
  return (
    <>
      <Field label="Where it stands">
        <select value={job.stage} onChange={(event) => onMove(job.id, event.target.value)}>
          {Object.entries(stages)
            .filter(([name]) => name !== "saved")
            .map(([name, words]) => (
              <option key={name} value={name}>
                {words}
              </option>
            ))}
        </select>
      </Field>
      <Plan key={`${job.stage}${job.next_step}${job.next_step_on}`} job={job} />
      <div className="grid">
        <div>
          <p className="dim small">Applied</p>
          <h3>{longDay(job.applied_on)}</h3>
        </div>
        <div>
          <p className="dim small">Fit that day</p>
          <h3>{job.applied_fit === null ? "Not matched" : `${job.applied_fit}%`}</h3>
        </div>
      </div>
      <div className="stack">
        <p className="dim small">What you sent</p>
        {job.has_file ? (
          <div>
            <a className="button" href={`/api/jobs/${job.id}/sent-resume`} download>
              Download {job.resume_name}
            </a>
          </div>
        ) : (
          <p>{job.resume_name || "No resume was recorded."}</p>
        )}
        <OutLink to={job.url}>Open the job page</OutLink>
      </div>
      <div>
        <p className="dim small">History</p>
        {job.history.map((event, index) => (
          <p key={index}>
            <span className="dim">{longDay(event.on)}</span> {event.what}
          </p>
        ))}
      </div>
      <Problem text={problem} />
      {undoing ? (
        <Note
          look="warn"
          action={
            <>
              <Button
                onClick={() => act(() => send(`/jobs/${job.id}/not-applied`), "The job is back at Not applied yet")}
              >
                Yes, undo it
              </Button>
              <Button onClick={() => setUndoing(false)}>Cancel</Button>
            </>
          }
        >
          This deletes the application date and the saved copy of the match.
        </Note>
      ) : (
        <div className="buttons">
          <Button look="ghost" onClick={() => setUndoing(true)}>
            I haven’t applied after all
          </Button>
          <RemoveButton job={job} />
        </div>
      )}
    </>
  );
}

function Plan({ job }) {
  const [plan, setPlan] = useState({
    next_step: job.next_step,
    next_step_on: job.next_step_on || "",
    notes: job.notes,
  });
  const { act, problem, busy } = useAction();
  const set = (field) => (event) => setPlan({ ...plan, [field]: event.target.value });
  const save = (event) => {
    event.preventDefault();
    act(() => send(`/jobs/${job.id}/plan`, { ...plan, next_step_on: plan.next_step_on || null }), "Saved");
  };
  return (
    <form className="stack" onSubmit={save}>
      <div className="grid">
        <Field label="Next step">
          <input value={plan.next_step} placeholder="Such as Interview" onChange={set("next_step")} />
        </Field>
        <Field label="On">
          <input type="date" value={plan.next_step_on} onChange={set("next_step_on")} />
        </Field>
      </div>
      <Field label="Notes">
        <textarea rows="3" value={plan.notes} onChange={set("notes")} />
      </Field>
      <Problem text={problem} />
      <div className="buttons">
        <Button type="submit" disabled={busy}>
          Save
        </Button>
      </div>
    </form>
  );
}

// The Apply step of a job: choose the resume, copy your details into the form, then record that you applied.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp, useData } from "../hooks.js";
import { Button, Field, Loading, Note, OutLink, Problem } from "../parts.jsx";
import { longDay, today } from "../words.js";

export default function Apply({ job, onMove }) {
  const { data: kit, problem } = useData("/apply-kit");
  if (job.stage === "closed")
    return (
      <Note action={<Button onClick={() => onMove(job.id, "saved")}>Pick it up again</Button>}>
        You put this job aside.
      </Note>
    );
  if (!kit) return <Loading problem={problem} />;
  const missing = job.requirements.filter((one) => one.level === "gap" && one.importance === "must");
  return (
    <>
      <Step number="1" title="Choose your resume">
        <p className="dim">
          {kit.resumes[0]
            ? `Use your main resume, ${kit.resumes[0].name}.`
            : "Use your main resume. You haven’t added it to the app yet."}
        </p>
        {job.matched_at && job.to_match > 0 && (
          <p className="small second-look">This job’s match isn’t based on your newest facts.</p>
        )}
        {missing.length > 0 && (
          <details>
            <summary>Must-haves your facts don’t show ({missing.length})</summary>
            {missing.map((one) => (
              <p key={one.id}>{one.wording}</p>
            ))}
          </details>
        )}
      </Step>
      <Step number="2" title="Fill in the application">
        {job.url ? (
          <OutLink to={job.url} look="main">
            Open the job page
          </OutLink>
        ) : (
          <AddLink job={job} />
        )}
        <p className="dim">Copy these into the employer’s form.</p>
        <div className="full">
          {[...kit.details, ...kit.answers].map((one) => (
            <CopyLine key={one.label} {...one} />
          ))}
        </div>
        <Button look="ghost" onClick={() => go("answers")}>
          Add more answers
        </Button>
      </Step>
      <Step number="3" title="Record it">
        <p className="dim">
          Do this after you have submitted the application. It keeps the match and the resume exactly as they are now.
        </p>
        <RecordForm job={job} kit={kit} />
      </Step>
    </>
  );
}

const Step = ({ number, title, children }) => (
  <section className="step">
    <b>{number}</b>
    <div>
      <h3>{title}</h3>
      {children}
    </div>
  </section>
);

function CopyLine({ label, value, ask }) {
  const { say } = useApp();
  const copy = () =>
    navigator.clipboard.writeText(value).then(
      () => say("Copied"),
      () => say("Your browser didn’t allow copying. Select the text instead"),
    );
  return (
    <div className="line">
      <span>
        <span className="dim small">
          {label}
          {ask && ". Check it for this job"}
        </span>
        <br />
        {value}
      </span>
      <Button aria-label={`Copy ${label}`} onClick={copy}>
        Copy
      </Button>
    </div>
  );
}

function AddLink({ job }) {
  const [link, setLink] = useState("");
  const { act, problem, busy } = useAction();
  const save = (event) => {
    event.preventDefault();
    act(() => send(`/jobs/${job.id}/link`, { link }), "Link saved");
  };
  return (
    <form className="inline full" onSubmit={save}>
      <Field label="Link to the job page">
        <input value={link} placeholder="https://" onChange={(event) => setLink(event.target.value)} />
      </Field>
      <Button type="submit" disabled={busy || !link.trim()}>
        Save link
      </Button>
      <Problem text={problem} />
    </form>
  );
}

function RecordForm({ job, kit }) {
  const [sent, setSent] = useState(kit.resumes[0]?.id ? String(kit.resumes[0].id) : "none"); // a resume's ID, "other" or "none"
  const [file, setFile] = useState(null);
  const [day, setDay] = useState(today());
  const { act, problem, busy } = useAction();
  const record = async (event) => {
    event.preventDefault();
    const form = new FormData();
    form.append("applied_on", day);
    if (sent === "other") form.append("file", file);
    else if (sent !== "none") form.append("resume_id", sent);
    if (await act(() => send(`/jobs/${job.id}/applied`, form), "Application recorded")) go(`tracker/${job.id}`);
  };
  return (
    <form className="stack full" onSubmit={record}>
      <Field label="Which resume did you send?">
        <select value={sent} onChange={(event) => setSent(event.target.value)}>
          {kit.resumes.map((one) => (
            <option key={one.id} value={one.id}>
              {one.name} (added {longDay(one.added)})
            </option>
          ))}
          <option value="none">Don’t record one</option>
          <option value="other">Another file</option>
        </select>
      </Field>
      {sent === "other" && (
        <Field label="The file you sent">
          <input
            type="file"
            required
            accept={kit.file_types.map((type) => "." + type).join()}
            onChange={(event) => setFile(event.target.files[0])}
          />
        </Field>
      )}
      <Field label="Date you applied">
        <input type="date" required max={today()} value={day} onChange={(event) => setDay(event.target.value)} />
      </Field>
      <Problem text={problem} />
      <Button look="main" type="submit" disabled={busy}>
        I have applied
      </Button>
    </form>
  );
}

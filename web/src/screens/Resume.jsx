// Your main resume: read it or a newer version of it, get it reviewed, and keep your contact details.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp, useData } from "../hooks.js";
import { Button, Field, Loading, Note, Problem, Tabs } from "../parts.jsx";
import { capital, count, joined, longDay } from "../words.js";

export default function Resume({ address, hasKey }) {
  const { data, problem } = useData("/resume");
  const tab = ["review", "contact"].includes(address[0]) ? address[0] : "main";
  const Tab = { main: MainResume, review: Review, contact: Contact }[tab];
  return (
    <div className="page">
      <div className="head">
        <h1>Resumes</h1>
      </div>
      <Tabs
        value={tab}
        onChange={(name) => go(`resume/${name}`)}
        options={[
          ["main", "Main resume"],
          ["review", "Review"],
          ["contact", "Contact details"],
        ]}
      />
      {data ? <Tab data={data} hasKey={hasKey} /> : <Loading problem={problem} />}
    </div>
  );
}

function MainResume({ data, hasKey }) {
  const { startTask, tasks } = useApp();
  const { act, problem } = useAction();
  const [file, setFile] = useState(null);
  const report = tasks["read-resume"]?.result;
  const newest = data.resumes[0];
  const read = (event) => {
    event.preventDefault();
    const form = new FormData();
    form.append("file", file);
    act(() => startTask("/resume", form));
    event.target.reset();
    setFile(null);
  };
  return (
    <>
      {report && (
        <Note
          action={
            <>
              {report.new_facts > 0 && (
                <Button look="main" onClick={() => go("facts")}>
                  Check them
                </Button>
              )}
              {report.new_facts === 0 && report.changes > 0 && (
                <Button look="main" onClick={() => go("facts")}>
                  Decide
                </Button>
              )}
            </>
          }
        >
          <b>Your resume has been read.</b> New draft facts: {report.new_facts}. New skills: {report.new_skills}.
          {report.already_saved > 0 && ` Same as before: ${report.already_saved}.`}
          {report.changes > 0 && ` Reworded, gone or otherwise different: ${report.changes}.`}
        </Note>
      )}
      {report?.unplaced.length > 0 && (
        <details open>
          <summary>Lines not turned into facts ({report.unplaced.length})</summary>
          <p className="dim small">If any of these is real work, add it under Career facts, Add work.</p>
          {report.unplaced.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </details>
      )}
      <section>
        {newest ? (
          <>
            <div>
              <p className="dim small">Last added {longDay(newest.added)}</p>
              <h2>{newest.name}</h2>
              <p className="dim">
                {count(data.approved, "approved fact")}, {data.drafts} to check
              </p>
            </div>
            <h2>Add a newer version</h2>
            <p>
              You will see what is new, reworded or gone, and decide on each. Jobs you applied to stay as they are. The
              others are marked if a change could affect them.
            </p>
          </>
        ) : (
          <>
            <h2>Add your resume</h2>
            <p>
              Claude sorts it into separate facts, with the wording copied exactly. Nothing counts until you approve it.
              The Word version works best.
            </p>
          </>
        )}
        <form className="stack" onSubmit={read}>
          <Field label="Resume file">
            <input
              type="file"
              accept={data.file_types.map((type) => "." + type).join()}
              onChange={(event) => setFile(event.target.files[0])}
            />
          </Field>
          <Problem text={problem} />
          <div>
            <Button look="main" type="submit" disabled={!file || !hasKey || tasks["read-resume"]?.running}>
              {tasks["read-resume"]?.running ? "Reading…" : "Read my resume"}
            </Button>
          </div>
        </form>
      </section>
    </>
  );
}

// --- Review -----------------------------------------------------------------------------------------

function Review({ data, hasKey }) {
  const { startTask, tasks } = useApp();
  const { act, problem } = useAction();
  if (!data.facts)
    return (
      <Note action={<Button onClick={() => go("resume")}>Add your resume</Button>}>
        There is nothing to review yet.
      </Note>
    );
  return (
    <>
      <p>
        Looks for vague, long or unclear bullets and asks you about each one. It never guesses an answer, and nothing
        changes until you accept it.
      </p>
      <Problem text={problem} />
      <div>
        <Button
          look={data.notes.length ? "" : "main"}
          disabled={!hasKey || tasks.review?.running}
          onClick={() => act(() => startTask("/review", {}))}
        >
          {tasks.review?.running ? "Reviewing…" : "Review my resume"}
        </Button>
      </div>
      {data.notes.length > 0 && <h2>{data.notes.length} to look at</h2>}
      {tasks.review?.result && data.notes.length === 0 && <Note>No open comments.</Note>}
      {data.notes.map((note) => (
        <ReviewNote key={note.id + note.suggestion} note={note} hasKey={hasKey} />
      ))}
      {data.skills_without_example.length > 0 && (
        <section>
          <h2>Skills with no example</h2>
          <p className="dim">
            These are on your skills list, but no fact uses that exact name. An interviewer may ask where you used them.
          </p>
          <p>{data.skills_without_example.join(", ")}</p>
        </section>
      )}
    </>
  );
}

function ReviewNote({ note, hasKey }) {
  const { startTask, tasks } = useApp();
  const { act, problem, busy } = useAction();
  const [answer, setAnswer] = useState(note.answer);
  const [wording, setWording] = useState(note.suggestion);
  const dismiss = () => act(() => send(`/review/${note.id}/dismiss`));
  return (
    <div className="change">
      <span className="dim small">{joined([note.code, note.about, capital(note.issue)])}</span>
      <p>{note.wording}</p>
      <p>
        <b>{note.comment}</b> {note.question}
      </p>
      {note.suggestion ? (
        <>
          <Field label="Suggested wording, which you can edit">
            <textarea rows="3" value={wording} onChange={(event) => setWording(event.target.value)} />
          </Field>
          {note.warning && <p className="small second-look">{note.warning} Use this wording only if that is true.</p>}
          <Problem text={problem} />
          <div className="buttons">
            <Button
              look="main"
              disabled={busy}
              onClick={() => act(() => send(`/review/${note.id}/accept`, { text: wording }), "New wording saved")}
            >
              Use this wording
            </Button>
            <Button onClick={dismiss}>Keep the current one</Button>
          </div>
        </>
      ) : (
        <>
          <Field label="Your answer">
            <textarea rows="2" value={answer} onChange={(event) => setAnswer(event.target.value)} />
          </Field>
          <Problem text={problem} />
          <div className="buttons">
            <Button
              look="main"
              disabled={!hasKey || !answer.trim() || tasks.suggest?.running}
              onClick={() => act(() => startTask(`/review/${note.id}/suggest`, { text: answer }))}
            >
              Suggest new wording
            </Button>
            <Button onClick={dismiss}>Leave as it is</Button>
          </div>
        </>
      )}
    </div>
  );
}

// --- Contact details -----------------------------------------------------------------------------------

const FIELDS = {
  full_name: "Full name",
  headline: "Headline",
  email: "Email",
  phone: "Phone",
  location: "Location",
  linkedin: "LinkedIn",
  github: "GitHub",
};

function Contact({ data }) {
  const [changed, setChanged] = useState({});
  const { act, problem, busy } = useAction();
  const profile = { ...data.profile, ...changed };
  const set = (field) => (event) => setChanged({ ...changed, [field]: event.target.value });
  const save = (event) => {
    event.preventDefault();
    act(() => send("/profile", profile), "Contact details saved");
  };
  return (
    <form className="box" onSubmit={save}>
      <p className="dim">
        Used when you copy your details into an application. Email addresses and phone numbers are never sent to Claude.
      </p>
      <div className="grid">
        {Object.entries(FIELDS).map(([name, label]) => (
          <Field key={name} label={label}>
            <input value={profile[name]} onChange={set(name)} />
          </Field>
        ))}
      </div>
      <Field label="Resume summary">
        <textarea rows="4" value={profile.summary} onChange={set("summary")} />
      </Field>
      <Problem text={problem} />
      <div>
        <Button look="main" type="submit" disabled={busy}>
          Save contact details
        </Button>
      </div>
    </form>
  );
}

// Add work the app doesn't know yet: with Claude asking questions, or worded by yourself.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp, useRemembered } from "../hooks.js";
import { Button, Field, Note, Problem } from "../parts.jsx";
import { EntryFields, FactFields, toServer } from "./FactForms.jsx";

export default function AddWork({ data, hasKey }) {
  const { tasks } = useApp();
  const asked = tasks["quick-questions"]?.result;
  return (
    <>
      <section>
        <h2>With Claude’s help</h2>
        {!hasKey ? (
          <Note look="warn">This needs your Claude API key.</Note>
        ) : asked ? (
          <Questions asked={asked} data={data} />
        ) : (
          <QuickNote />
        )}
      </section>
      <details>
        <summary>Word a fact yourself</summary>
        <NewFact data={data} />
      </details>
      <details>
        <summary>Add a job, project or degree</summary>
        <NewEntry kinds={data.kinds} />
      </details>
    </>
  );
}

function QuickNote() {
  const { startTask, tasks } = useApp();
  const { act, problem } = useAction();
  const [note, setNote] = useRemembered("quick.note", "");
  const [link, setLink] = useRemembered("quick.link", "");
  const [file, setFile] = useState(null);
  const start = (event) => {
    event.preventDefault();
    const form = new FormData();
    form.append("note", note);
    form.append("link", link);
    if (file) form.append("file", file);
    act(() => startTask("/quick-add/questions", form));
  };
  return (
    <form className="stack" onSubmit={start}>
      <Field label="What did you work on?">
        <textarea
          rows="5"
          value={note}
          placeholder="Rough is fine: what it was, what you did, what changed because of it"
          onChange={(event) => setNote(event.target.value)}
        />
      </Field>
      <div className="grid">
        <Field label="GitHub repo (optional)" help="The app reads the README of a public repo">
          <input
            value={link}
            placeholder="https://github.com/name/project"
            onChange={(event) => setLink(event.target.value)}
          />
        </Field>
        <Field label="Document (optional)" help="Word, PDF or text">
          <input type="file" accept=".docx,.pdf,.txt,.md" onChange={(event) => setFile(event.target.files[0])} />
        </Field>
      </div>
      <p className="dim small">
        The note and anything you attach are sent to Claude. Don’t attach confidential work documents.
      </p>
      <Problem text={problem} />
      <div>
        <Button look="main" type="submit" disabled={!note.trim() || tasks["quick-questions"]?.running}>
          Continue
        </Button>
      </div>
    </form>
  );
}

function Questions({ asked, data }) {
  const { startTask, forgetTask, tasks, say } = useApp();
  const { act, problem } = useAction();
  const [answers, setAnswers] = useRemembered("quick.answers", {}); // by question
  const [entry, setEntry] = useRemembered("quick.entry", ""); // an ID, or "" for a new project
  const [project, setProject] = useRemembered("quick.project", "");
  const clear = () =>
    ["quick.note", "quick.link", "quick.answers", "quick.entry", "quick.project"].forEach((name) =>
      sessionStorage.removeItem(name),
    );
  const draft = () =>
    act(() =>
      startTask(
        "/quick-add/facts",
        {
          name: asked.name,
          kind: asked.kind,
          material: asked.material,
          answers: asked.questions.map((question) => [question, answers[question] || ""]),
          experience_id: entry ? Number(entry) : null,
          new_project: entry ? "" : project,
        },
        (result) => {
          clear();
          say(`Draft facts saved: ${result.saved}`, "Check them", () => go("facts/facts"));
        },
      ),
    );
  return (
    <div className="stack">
      <Note>
        <b>What Claude understood.</b> {asked.understood}
      </Note>
      <p>Answer what you can. Anything you leave blank is left out of the facts.</p>
      {asked.questions.map((question) => (
        <Field key={question} label={question}>
          <textarea
            rows="2"
            value={answers[question] || ""}
            onChange={(event) => setAnswers({ ...answers, [question]: event.target.value })}
          />
        </Field>
      ))}
      <div className="grid">
        <Field label="Which job or project is this part of?">
          <select value={entry} onChange={(event) => setEntry(event.target.value)}>
            <option value="">A new project</option>
            {data.entries.map((one) => (
              <option key={one.id} value={one.id}>
                {one.label}
              </option>
            ))}
          </select>
        </Field>
        {!entry && (
          <Field label="Project name">
            <input value={project} onChange={(event) => setProject(event.target.value)} />
          </Field>
        )}
      </div>
      <Problem text={problem} />
      <div className="buttons">
        <Button look="main" disabled={(!entry && !project.trim()) || tasks["quick-facts"]?.running} onClick={draft}>
          Draft the facts
        </Button>
        <Button
          disabled={tasks["quick-facts"]?.running}
          onClick={() => {
            clear();
            forgetTask("quick-questions");
          }}
        >
          Start over
        </Button>
      </div>
    </div>
  );
}

function NewFact({ data }) {
  const empty = { wording: "", experience_id: null, category: "responsibility", work_area: "", skills: "", notes: "" };
  const [value, setValue] = useState(empty);
  const { act, problem, busy } = useAction();
  const save = async (event) => {
    event.preventDefault();
    if (await act(() => send("/facts", toServer(value)), "Fact saved and approved")) setValue(empty);
  };
  return (
    <form className="stack" onSubmit={save}>
      <p className="dim">You typed it yourself, so it is approved as soon as you save it.</p>
      <FactFields value={value} onChange={setValue} data={data} />
      <Problem text={problem} />
      <div>
        <Button look="main" type="submit" disabled={busy || !value.wording.trim()}>
          Save fact
        </Button>
      </div>
    </form>
  );
}

function NewEntry({ kinds }) {
  const empty = { organisation: "", title: "", start_date: "", end_date: "", location: "", kind: "job" };
  const [value, setValue] = useState(empty);
  const { act, problem, busy } = useAction();
  const save = async (event) => {
    event.preventDefault();
    if (await act(() => send("/entries", value), "Saved")) setValue(empty);
  };
  return (
    <form className="stack" onSubmit={save}>
      <EntryFields value={value} onChange={setValue} kinds={kinds} />
      <Problem text={problem} />
      <div>
        <Button look="main" type="submit" disabled={busy || !value.organisation.trim()}>
          Save
        </Button>
      </div>
    </form>
  );
}

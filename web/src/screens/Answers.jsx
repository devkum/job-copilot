// The answer bank: your answers to the questions that application forms keep asking.
import { useState } from "react";
import { send } from "../api.js";
import { useAction, useData } from "../hooks.js";
import { Button, Dialog, Field, Icon, Loading, Problem, Tag } from "../parts.jsx";

export default function Answers() {
  const { data: rows, problem } = useData("/answers");
  const [open, setOpen] = useState(null); // a saved question, or "new"
  if (!rows)
    return (
      <div className="page">
        <h1>Answer bank</h1>
        <Loading problem={problem} />
      </div>
    );
  const topics = [...new Set(rows.map((row) => row.topic))];
  return (
    <div className="page">
      <div className="head">
        <h1>Answer bank</h1>
        <Button look="main" onClick={() => setOpen("new")}>
          <Icon name="plus" />
          Add a question
        </Button>
      </div>
      <p className="dim">
        Your answers to the questions application forms keep asking, ready to copy when you apply. They are never sent
        to Claude. Leave out passwords, ID numbers and diversity questions.
      </p>
      {topics.map((topic) => (
        <section key={topic}>
          <h2>{topic}</h2>
          {rows
            .filter((row) => row.topic === topic)
            .map((row) => (
              <div className="fact" key={row.id}>
                <div>
                  <h3>{row.question}</h3>
                  <p className={row.answer ? "" : "dim"}>{row.answer || "No answer yet"}</p>
                  {row.ask_each_time && <Tag>Check for each job</Tag>}
                </div>
                <Button aria-label={`${row.answer ? "Edit" : "Answer"}: ${row.question}`} onClick={() => setOpen(row)}>
                  {row.answer ? "Edit" : "Answer"}
                </Button>
              </div>
            ))}
        </section>
      ))}
      {open && <EditAnswer row={open === "new" ? null : open} topics={topics} onClose={() => setOpen(null)} />}
    </div>
  );
}

function EditAnswer({ row, topics, onClose }) {
  const [value, setValue] = useState(row || { topic: "Other", question: "", answer: "", ask_each_time: false });
  const { act, problem, busy } = useAction();
  const set = (field) => (event) => setValue({ ...value, [field]: event.target.value });
  const run = async (address, body, done) => {
    if (await act(() => send(address, body), done)) onClose();
  };
  const save = (event) => {
    event.preventDefault();
    run(row ? `/answers/${row.id}` : "/answers", value, "Answer saved");
  };
  return (
    <Dialog title={row ? row.question : "Add a question"} onClose={onClose}>
      <form className="stack" onSubmit={save}>
        {!row && (
          <>
            <Field label="Question">
              <input value={value.question} onChange={set("question")} />
            </Field>
            <Field label="Topic">
              <input list="topics" value={value.topic} onChange={set("topic")} />
            </Field>
            <datalist id="topics">
              {topics.map((topic) => (
                <option key={topic} value={topic} />
              ))}
            </datalist>
          </>
        )}
        <Field label="Answer" help={row?.hint}>
          <textarea rows="3" value={value.answer} onChange={set("answer")} />
        </Field>
        <label className="check">
          <input
            type="checkbox"
            checked={value.ask_each_time}
            onChange={() => setValue({ ...value, ask_each_time: !value.ask_each_time })}
          />{" "}
          Remind me to check it for each job
        </label>
        <Problem text={problem} />
        <div className="buttons">
          <Button look="main" type="submit" disabled={busy}>
            Save
          </Button>
          {row && (
            <Button look="ghost" onClick={() => run(`/answers/${row.id}/delete`, {}, "Question deleted")}>
              Delete question
            </Button>
          )}
        </div>
      </form>
    </Dialog>
  );
}

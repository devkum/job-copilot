// Career facts: check, edit, approve and remove facts, jobs and skills, and decide on differences in a newer resume.
import { useState } from "react";
import { send } from "../api.js";
import { go, useAction, useApp, useData } from "../hooks.js";
import { Button, Chips, Dialog, Field, Loading, Note, Problem, Tabs, Tag } from "../parts.jsx";
import { count, joined, wordChanges } from "../words.js";
import AddWork from "./AddWork.jsx";
import { EntryFields, FactFields, toServer } from "./FactForms.jsx";

export default function Facts({ address, hasKey }) {
  const { data, problem } = useData("/career");
  const tab = ["skills", "add"].includes(address[0]) ? address[0] : "facts";
  return (
    <div className="page">
      <div className="head">
        <h1>Career facts</h1>
      </div>
      <Tabs
        value={tab}
        onChange={(name) => go(`facts/${name}`)}
        options={[
          ["facts", "Facts"],
          ["skills", "Skills"],
          ["add", "Add work"],
        ]}
      />
      {!data ? (
        <Loading problem={problem} />
      ) : tab === "facts" ? (
        <FactList data={data} />
      ) : tab === "skills" ? (
        <Skills data={data} />
      ) : (
        <AddWork data={data} hasKey={hasKey} />
      )}
    </div>
  );
}

// --- Facts ----------------------------------------------------------------------------------------

function FactList({ data }) {
  const [view, setView] = useState(data.facts.some((fact) => fact.status === "draft") ? "draft" : "approved");
  const [editing, setEditing] = useState(null); // { fact } or { entry }
  const { act, problem } = useAction();
  const facts = data.facts.filter((fact) => fact.status === view);
  const setStatus = (ids, status) => act(() => send("/facts/status", { ids, status }));

  const drafts = data.facts.filter((fact) => fact.status === "draft");
  const [approvingAll, setApprovingAll] = useState(false);

  const views = [
    ["draft", "To check"],
    ["approved", "Approved"],
    ["removed", "Removed"],
  ];
  const options = views.map(([status, words]) => [
    status,
    `${words} ${data.facts.filter((fact) => fact.status === status).length}`,
  ]);
  // Facts are grouped by job. The last group is for facts that aren't linked to one.
  const groups = [...data.entries, null]
    .map((entry) => ({ entry, facts: facts.filter((fact) => fact.experience_id === (entry?.id ?? null)) }))
    .filter(({ entry, facts }) => facts.length > 0 || (view === "draft" && entry?.status === "draft"));

  return (
    <>
      {data.changes.length > 0 && <Changes changes={data.changes} />}
      <Chips label="Show" options={options} value={view} onChange={setView} />
      <Problem text={problem} />
      {view === "draft" && drafts.length > 1 && (
        <Note
          action={
            <Button look="main" onClick={() => setApprovingAll(true)}>
              Approve all facts
            </Button>
          }
        >
          <b>{drafts.length} facts to check.</b> Matching only uses facts you approved.
        </Note>
      )}
      {approvingAll && (
        <ApproveAll
          drafts={drafts}
          entries={data.entries.filter((entry) => entry.status === "draft")}
          onClose={() => setApprovingAll(false)}
        />
      )}
      {groups.length === 0 && (
        <p className="dim empty">
          {{ draft: "Nothing to check.", approved: "No approved facts yet.", removed: "Nothing removed." }[view]}
        </p>
      )}
      {data.facts.length === 0 && (
        <Button look="main" onClick={() => go("resume")}>
          Add your resume
        </Button>
      )}

      {groups.map(({ entry, facts }) => (
        <section key={entry?.id ?? "none"}>
          <div className="head">
            <div>
              <h2>{entry ? entry.label : "Not linked to a job"}</h2>
              {entry && (
                <p className="dim">
                  {joined([joined([entry.start_date, entry.end_date], " to ") || "No dates", entry.location])}
                </p>
              )}
            </div>
            {entry && (
              <div className="buttons">
                {entry.status === "draft" && (
                  <Button look="main" onClick={() => act(() => send(`/entries/${entry.id}/confirm`))}>
                    Details are right
                  </Button>
                )}
                <Button onClick={() => setEditing({ entry })}>Edit</Button>
              </div>
            )}
          </div>
          {[...new Set(facts.map((fact) => fact.work_area))].map((area) => {
            const inArea = facts.filter((fact) => fact.work_area === area);
            // Facts with a warning are left out, so they always get a look of their own.
            const clean = inArea.filter((fact) => fact.status === "draft" && !fact.warning).map((fact) => fact.id);
            return (
              <div className="area" key={area}>
                {area && <h3>{area}</h3>}
                {inArea.map((fact) => (
                  <Fact key={fact.id} fact={fact} setStatus={setStatus} onEdit={() => setEditing({ fact })} />
                ))}
                {clean.length > 1 && (
                  <Button onClick={() => setStatus(clean, "approved")}>Approve these {clean.length}</Button>
                )}
              </div>
            );
          })}
        </section>
      ))}
      {editing?.fact && <EditFact fact={editing.fact} data={data} onClose={() => setEditing(null)} />}
      {editing?.entry && <EditEntry entry={editing.entry} kinds={data.kinds} onClose={() => setEditing(null)} />}
    </>
  );
}

// Approve everything in one go. Facts with a warning wait, because something about them needs a look first.
function ApproveAll({ drafts, entries, onClose }) {
  const { say, refresh } = useApp();
  const { act, problem, busy } = useAction();
  const [withEntries, setWithEntries] = useState(false);
  const ids = drafts.filter((fact) => !fact.warning).map((fact) => fact.id);
  const left = drafts.length - ids.length;

  const approve = () =>
    act(async () => {
      await send("/facts/status", { ids, status: "approved" });
      if (withEntries) for (const entry of entries) await send(`/entries/${entry.id}/confirm`);
      onClose();
      say(`${count(ids.length, "fact")} approved`, "Undo", () =>
        send("/facts/status", { ids, status: "draft" }).then(refresh, (error) => say(error.message)),
      );
    });

  return (
    <Dialog title={`Approve ${count(ids.length, "fact")}?`} onClose={onClose}>
      <p>Approved facts can go on your resumes, so each one should be true and something you can explain.</p>
      {left > 0 && <p>{count(left, "fact")} with a warning will stay under To check, so you can look at them first.</p>}
      {entries.length > 0 && (
        <label className="check">
          <input type="checkbox" checked={withEntries} onChange={() => setWithEntries(!withEntries)} />
          <span>
            Also confirm {count(entries.length, "job, project or degree", "jobs, projects and degrees")}
            <span className="dim small block">
              Tick this if their titles and dates are right. Until you confirm them, they don’t count towards years of
              experience or education.
            </span>
          </span>
        </label>
      )}
      <Problem text={problem} />
      <div className="buttons">
        <Button look="main" disabled={busy || ids.length === 0} onClick={approve}>
          Approve {ids.length}
        </Button>
        <Button onClick={onClose}>Cancel</Button>
      </div>
    </Dialog>
  );
}

function Fact({ fact, setStatus, onEdit }) {
  return (
    <div className="fact">
      <div>
        <p>{fact.wording}</p>
        <span className="dim small">{joined([fact.code, ...fact.skills])}</span>
        {fact.warning && fact.status !== "removed" && <p className="small second-look">{fact.warning}</p>}
      </div>
      <div className="buttons">
        {fact.status === "removed" ? (
          <Button onClick={() => setStatus([fact.id], "draft")}>Bring back</Button>
        ) : (
          <>
            {fact.status === "draft" && (
              <Button look="main" onClick={() => setStatus([fact.id], "approved")}>
                Approve
              </Button>
            )}
            <Button onClick={onEdit}>Edit</Button>
            <Button look="ghost" onClick={() => setStatus([fact.id], "removed")}>
              Remove
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

function EditFact({ fact, data, onClose }) {
  const { wording, experience_id, category, work_area, notes } = fact;
  const [value, setValue] = useState({
    wording,
    experience_id,
    category,
    work_area,
    notes,
    skills: fact.skills.join(", "),
  });
  const { act, problem, busy } = useAction();
  const save = async (event) => {
    event.preventDefault();
    if (await act(() => send(`/facts/${fact.id}`, toServer(value)), "Saved")) onClose();
  };
  return (
    <Dialog title={`Edit ${fact.code}`} onClose={onClose}>
      <form className="stack" onSubmit={save}>
        <FactFields value={value} onChange={setValue} data={data} />
        {fact.original_wording !== fact.wording && <p className="dim small">Original: {fact.original_wording}</p>}
        <Problem text={problem} />
        <div className="buttons">
          <Button look="main" type="submit" disabled={busy}>
            Save
          </Button>
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Dialog>
  );
}

function EditEntry({ entry, kinds, onClose }) {
  const { organisation, title, start_date, end_date, location, kind } = entry;
  const [value, setValue] = useState({ organisation, title, start_date, end_date, location, kind });
  const { act, problem, busy } = useAction();
  const run = async (address, body) => {
    if (await act(() => send(address, body), "Saved")) onClose();
  };
  return (
    <Dialog title="Edit job or project" onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          run(`/entries/${entry.id}`, value);
        }}
      >
        <EntryFields value={value} onChange={setValue} kinds={kinds} />
        <Problem text={problem} />
        <div className="buttons">
          <Button look="main" type="submit" disabled={busy}>
            Save
          </Button>
          <Button look="ghost" onClick={() => run(`/entries/${entry.id}/remove`)}>
            Remove this entry
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

// --- Differences in a newer resume -------------------------------------------------------------------

const CHANGE = {
  changed: "Reworded",
  gone: "Not in the new resume",
  "end date": "New end date",
  headline: "New headline",
  summary: "New summary",
};

function Changes({ changes }) {
  const { act, problem } = useAction();
  return (
    <section>
      <h2>Your newer resume is different</h2>
      <Problem text={problem} />
      {changes.map((change) => {
        const gone = change.kind === "gone";
        const decide = (answer, done) => () => act(() => send(`/changes/${change.id}/${answer}`), done);
        return (
          <div className="change" key={change.id}>
            <div>
              <Tag look={gone ? "warn" : "accent"}>{CHANGE[change.kind]}</Tag>{" "}
              <span className="dim small">{joined([change.code, change.about]) || "Your profile"}</span>
            </div>
            {gone ? (
              <p>{change.now}</p>
            ) : (
              <p>
                {wordChanges(change.now, change.new).map(({ kind, words }, index) =>
                  kind === "old" ? (
                    <del key={index}>{words} </del>
                  ) : kind === "new" ? (
                    <ins key={index}>{words} </ins>
                  ) : (
                    <span key={index}>{words} </span>
                  ),
                )}
              </p>
            )}
            <div className="buttons">
              <Button look={gone ? "" : "main"} onClick={decide("accept", gone ? "Fact removed" : "New version saved")}>
                {gone ? "Remove this fact" : "Use the new version"}
              </Button>
              <Button onClick={decide("keep")}>{gone ? "Keep it" : "Keep the current one"}</Button>
            </div>
          </div>
        );
      })}
    </section>
  );
}

// --- Skills -------------------------------------------------------------------------------------------

function Skills({ data }) {
  const [fresh, setFresh] = useState({ name: "", group: "" });
  const { act, problem, busy } = useAction();
  const setStatus = (skill, status) => act(() => send("/skills/status", { ids: [skill.id], status }));
  const add = async (event) => {
    event.preventDefault();
    if (await act(() => send("/skills", fresh), "Skill added")) setFresh({ name: "", group: "" });
  };
  return (
    <>
      <p>Tick a skill if you could answer interview questions about it.</p>
      <Problem text={problem} />
      {data.repeats.map((pair) => (
        <Note
          key={pair.extra_id}
          action={
            <Button
              onClick={() =>
                act(() => send("/skills/merge", { keep_id: pair.keep_id, extra_id: pair.extra_id }), "Merged")
              }
            >
              Keep only {pair.keep}
            </Button>
          }
        >
          <b>{pair.extra}</b> and <b>{pair.keep}</b> may be the same skill.
        </Note>
      ))}
      {data.skills.length === 0 && <p className="dim empty">No skills yet. They are added when your resume is read.</p>}
      {[...new Set(data.skills.map((skill) => skill.group))].map((group) => (
        <section key={group}>
          <h3>{group || "Found in your facts"}</h3>
          {data.skills
            .filter((skill) => skill.group === group)
            .map((skill) => (
              <div className="line" key={skill.id}>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={skill.approved}
                    disabled={busy}
                    onChange={() => setStatus(skill, skill.approved ? "draft" : "approved")}
                  />
                  <span>
                    {skill.name}{" "}
                    <span className="dim small">
                      {skill.facts === 0 ? "no fact names it" : skill.facts === 1 ? "1 fact" : `${skill.facts} facts`}
                    </span>
                  </span>
                </label>
                <Button look="ghost" aria-label={`Remove ${skill.name}`} onClick={() => setStatus(skill, "removed")}>
                  Remove
                </Button>
              </div>
            ))}
        </section>
      ))}
      <form className="inline" onSubmit={add}>
        <Field label="New skill">
          <input value={fresh.name} onChange={(event) => setFresh({ ...fresh, name: event.target.value })} />
        </Field>
        <Field label="Group (optional)">
          <input value={fresh.group} onChange={(event) => setFresh({ ...fresh, group: event.target.value })} />
        </Field>
        <Button type="submit" disabled={busy || !fresh.name.trim()}>
          Add skill
        </Button>
      </form>
    </>
  );
}

// The window with the companies you follow: look some up by name or link, check what was found, and follow them.
import { useState } from "react";
import { send } from "../api.js";
import { useAction, useApp } from "../hooks.js";
import { Button, Dialog, Field, OutLink, Problem, TaskStatus } from "../parts.jsx";
import { count } from "../words.js";

export default function Companies({ companies, onClose }) {
  const { tasks } = useApp();
  const found = tasks.companies?.result;
  return (
    <Dialog title="Companies you follow" onClose={onClose}>
      {found ? <Check found={found} /> : <LookUp />}
      <List companies={companies} />
    </Dialog>
  );
}

// --- Step 1: type names or links ---------------------------------------------------------------

function LookUp() {
  const [text, setText] = useState("");
  const { startTask, tasks } = useApp();
  const { act, problem } = useAction();
  const running = tasks.companies?.running;
  const look = (event) => {
    event.preventDefault();
    act(() => startTask("/find/look-up", { text }));
  };
  return (
    <form className="stack" onSubmit={look}>
      <Field
        label="Add companies, one on each line"
        help="Type a name, a link to the careers page, or both. You can paste a whole column from a spreadsheet."
      >
        <textarea
          rows="4"
          value={text}
          placeholder={"Example Rides\nhttps://jobs.lever.co/example"}
          onChange={(event) => setText(event.target.value)}
        />
      </Field>
      <Problem text={problem} />
      <TaskStatus kind="companies" />
      <div className="buttons">
        <Button look="main" type="submit" disabled={running || !text.trim()}>
          {running ? "Looking…" : "Look up"}
        </Button>
      </div>
    </form>
  );
}

// --- Step 2: check that these are the right companies --------------------------------------------

function Check({ found }) {
  const { forgetTask } = useApp();
  const { act, problem, busy } = useAction();
  const [skipped, setSkipped] = useState([]); // the lines you unticked
  const [chosen, setChosen] = useState({}); // which way to follow, by line. The first one unless you pick another
  const good = found.filter((one) => one.ways.length > 0);
  const bad = found.filter((one) => one.problem);
  const wayOf = (one) => one.ways[chosen[one.line] || 0];
  const wanted = good.filter((one) => !skipped.includes(one.line)).map(wayOf);

  const follow = () =>
    act(
      async () => {
        await send("/find/follow", { companies: wanted });
        await forgetTask("companies");
      },
      `${count(wanted.length, "company", "companies")} added`,
    );

  return (
    <div className="stack">
      {good.length > 0 && <p>Are these the right companies? Untick any that aren’t.</p>}
      <div>
        {good.map((one) => (
          <div className="line" key={one.line}>
            <label className="check">
              <input
                type="checkbox"
                checked={!skipped.includes(one.line)}
                onChange={() =>
                  setSkipped(
                    skipped.includes(one.line) ? skipped.filter((line) => line !== one.line) : [...skipped, one.line],
                  )
                }
              />
              <span>
                {wayOf(one).name}
                <span className="dim small block">{describe(wayOf(one))}</span>
              </span>
            </label>
            {one.ways.length > 1 && (
              <select
                aria-label={`Where to look for ${wayOf(one).name}`}
                value={chosen[one.line] || 0}
                onChange={(event) => setChosen({ ...chosen, [one.line]: Number(event.target.value) })}
              >
                {one.ways.map((way, index) => (
                  <option key={way.board} value={index}>
                    {way.site_name}
                  </option>
                ))}
              </select>
            )}
          </div>
        ))}
      </div>
      {bad.map((one) => (
        <p className="small" key={one.line}>
          <b>{one.line}</b>: {one.problem}
        </p>
      ))}
      <Problem text={problem} />
      <div className="buttons">
        {good.length > 0 && (
          <Button look="main" disabled={busy || wanted.length === 0} onClick={follow}>
            Follow {wanted.length}
          </Button>
        )}
        <Button onClick={() => forgetTask("companies")}>{good.length > 0 ? "Cancel" : "OK"}</Button>
      </div>
    </div>
  );
}

function describe(way) {
  const example = way.example && `Such as ${way.example}.`;
  if (!way.board.startsWith("hiringcafe/"))
    return `${count(way.jobs, "open job")} on its own ${way.site_name} list. ${example}`;
  if (example) return `Through Hiring Cafe. ${example}`;
  return "Hiring Cafe has no jobs for this name now. Searches will keep looking.";
}

// --- The list ------------------------------------------------------------------------------------

function List({ companies }) {
  const { act, problem, busy } = useAction();
  const [words, setWords] = useState("");
  const shown = companies.filter((company) => company.name.toLowerCase().includes(words.toLowerCase().trim()));
  return (
    <div className="stack">
      <div className="head">
        <h3>You follow {companies.length}</h3>
        {companies.length > 10 && (
          <input
            type="search"
            aria-label="Filter the companies"
            placeholder="Filter by name"
            value={words}
            onChange={(event) => setWords(event.target.value)}
          />
        )}
      </div>
      <p className="dim small">
        The app reads the whole job list of companies on Greenhouse, Lever and Ashby. For the others it asks Hiring
        Cafe, which gives at most one job per company for each role and place. Their careers pages may have more.
      </p>
      <Problem text={problem} />
      <div>
        {shown.map((company) => (
          <div className="line" key={company.board}>
            <span>
              {company.name} <span className="dim small">{company.site_name}</span>
            </span>
            <span className="buttons">
              <OutLink look="ghost" to={company.link}>
                Careers page
              </OutLink>
              <Button
                look="ghost"
                disabled={busy}
                aria-label={`Stop following ${company.name}`}
                onClick={() => act(() => send("/find/unfollow", { boards: [company.board] }))}
              >
                Remove
              </Button>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

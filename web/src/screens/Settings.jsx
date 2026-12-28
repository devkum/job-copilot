// How the app looks, the daily limit and backups.
import { useState } from "react";
import { send } from "../api.js";
import { useAction, useData } from "../hooks.js";
import { Button, Chips, Field, Loading, Problem } from "../parts.jsx";
import { chooseLook, currentLook } from "../look.js";

export default function Settings() {
  const { data, problem } = useData("/menu");
  const [look, setLook] = useState(currentLook());
  return (
    <div className="page">
      <h1>Settings</h1>
      <section className="box">
        <h2>Look</h2>
        <Chips
          label="Look"
          value={look}
          options={[
            ["dark", "Dark"],
            ["light", "Light"],
            ["pc", "Same as my PC"],
          ]}
          onChange={(name) => {
            chooseLook(name);
            setLook(name);
          }}
        />
      </section>
      <section className="box">
        <h2>Daily limit</h2>
        {data ? <Limit limit={data.limit} /> : <Loading problem={problem} />}
      </section>
      <section className="box">
        <h2>Backup</h2>
        <p className="dim">
          Everything is stored only on this PC, in the app’s data folder. Download a copy now and then, and keep it
          somewhere private.
        </p>
        <a className="button" href="/api/backup" download>
          Download a backup
        </a>
      </section>
    </div>
  );
}

function Limit({ limit }) {
  const [dollars, setDollars] = useState(limit.toFixed(2));
  const { act, problem, busy } = useAction();
  const save = (event) => {
    event.preventDefault();
    act(() => send("/limit", { dollars: Number(dollars) }), "Limit saved");
  };
  return (
    <form className="inline" onSubmit={save}>
      <Field label="Stop calling Claude after this many dollars in a day">
        <input
          type="number"
          min="0.05"
          step="0.05"
          required
          value={dollars}
          onChange={(event) => setDollars(event.target.value)}
        />
      </Field>
      <Button type="submit" disabled={busy}>
        Save limit
      </Button>
      <Problem text={problem} />
    </form>
  );
}

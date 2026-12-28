// What Claude cost, what caching saved, and the daily limit.
import { useState } from "react";
import { send } from "../api.js";
import { useAction, useData } from "../hooks.js";
import { Button, Field, Loading, Problem } from "../parts.jsx";
import { count, money } from "../words.js";

export default function Costs() {
  const { data, problem } = useData("/costs");
  if (!data)
    return (
      <div className="page">
        <h1>Costs</h1>
        <Loading problem={problem} />
      </div>
    );
  const dearest = Math.max(...data.tasks.map((task) => task.cost));
  return (
    <div className="page">
      <div className="head">
        <h1>Costs</h1>
      </div>
      <div className="score">
        <strong>{money(data.month)}</strong>
        <span className="dim">this month, and {money(data.today)} of it today</span>
      </div>
      {data.tasks.length > 0 && (
        <section>
          {data.tasks.map((task) => (
            <div className="bar" key={task.task + task.model}>
              <span>
                <b>{task.task}</b>
                <br />
                <span className="dim small">
                  {count(task.calls, "call")} with {task.model}
                </span>
              </span>
              <div>
                <i style={{ width: `${(100 * task.cost) / dearest}%` }} />
              </div>
              <span>{money(task.cost)}</span>
            </div>
          ))}
          <p className="dim">
            {data.cached_percent}% of what Claude read this month was text it had just read, at a lower price.
            {data.saved >= 0.0001 && ` That saved ${money(data.saved)}.`}
          </p>
        </section>
      )}

      <section>
        <h2>Daily limit</h2>
        <Limit limit={data.limit} />
      </section>

      <section>
        <h2>What the models cost</h2>
        <p className="dim">
          Pick one in the menu. The cheapest is enough for most jobs. For one that matters a lot, switch, then use Match
          everything again on that job.
        </p>
        <table>
          <thead>
            <tr>
              <th>US dollars per million tokens</th>
              <th>Reading</th>
              <th>Rereading</th>
              <th>Writing</th>
            </tr>
          </thead>
          <tbody>
            {data.prices.map((price) => (
              <tr key={price.model}>
                <th>{price.model}</th>
                <td>{price.input.toFixed(2)}</td>
                <td>{price.cached.toFixed(2)}</td>
                <td>{price.output.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="dim small">
          A token is about three quarters of a word. These are the app’s own estimates. Your bill is in the Claude
          Console.
        </p>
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

// The Match step of a job: the score, each requirement with the facts behind it, and the button that asks Claude.
import { go, useAction, useApp } from "../hooks.js";
import { Button, Note, Problem, Ring, Strip } from "../parts.jsx";
import { IMPORTANCE, LEVELS, count, longDay, money } from "../words.js";

export default function Match({ job, hasKey, onMove }) {
  if (job.applied_on)
    return (
      <>
        <Note>This is how the job matched your facts when you applied. Later changes don’t alter it.</Note>
        <Score job={job} />
      </>
    );
  if (!job.checked)
    return (
      <Note
        action={
          <Button look="main" onClick={() => go(`tracker/${job.id}/details`)}>
            Check the details
          </Button>
        }
      >
        First check what Claude read from the post.
      </Note>
    );
  if (!job.approved_facts)
    return (
      <Note look="warn" action={<Button onClick={() => go("facts")}>Approve some facts</Button>}>
        You have no approved facts yet, and only approved facts are used.
      </Note>
    );

  return (
    <>
      <Score job={job} />
      <MatchButton job={job} hasKey={hasKey} />
      <div className="buttons">
        {job.stage === "closed" ? (
          <Button onClick={() => onMove(job.id, "saved")}>Pick it up again</Button>
        ) : (
          <>
            <Button look={job.fit ? "main" : ""} onClick={() => go(`tracker/${job.id}/apply`)}>
              Apply to this job
            </Button>
            <Button look="ghost" onClick={() => onMove(job.id, "closed")}>
              Not pursuing
            </Button>
          </>
        )}
      </div>
    </>
  );
}

function MatchButton({ job, hasKey }) {
  const { startTask, tasks } = useApp();
  const { act, problem } = useAction();
  const again = job.to_match === 0; // everything is up to date, so this is only for trying another model
  const start = () => act(() => startTask(`/jobs/${job.id}/match`, { everything: again }));
  const words = again
    ? "Match everything again"
    : job.matched_at
      ? `Update ${count(job.to_match, "requirement")}`
      : "Match with my facts";
  return (
    <div className="stack">
      {!again && job.matched_at && (
        <Note look="warn">
          Your facts or this job’s requirements changed after the last match. That could affect {job.to_match} of{" "}
          {job.requirements.length} requirements.
        </Note>
      )}
      {!again && job.draft_facts > 0 && (
        <p className="dim small">
          {count(job.draft_facts, "draft fact")} won’t be used. Approve them first if they matter for this job.
        </p>
      )}
      {job.unconfirmed.length > 0 && (
        <Note look="warn" action={<Button onClick={() => go("facts")}>Career facts</Button>}>
          Dates and degrees only count once you click “Details are right” for: {job.unconfirmed.join("; ")}.
        </Note>
      )}
      {job.unclear_dates.length > 0 && (
        <Note look="warn">
          Years of experience may be too low, because the month and year aren’t clear for:{" "}
          {job.unclear_dates.join("; ")}.
        </Note>
      )}
      <Problem text={problem} />
      <div className="buttons">
        <Button look={again ? "" : "main"} disabled={!hasKey || tasks.match?.running} onClick={start}>
          {tasks.match?.running ? "Matching…" : words}
        </Button>
        <span className="dim small">
          About {money(job.match_cost)}
          {job.matched_at &&
            `. Last matched ${longDay(job.matched_at.slice(0, 10))}${job.matched_model && ` with ${job.matched_model}`}`}
        </span>
      </div>
    </div>
  );
}

function Score({ job }) {
  const { fit, requirements } = job;
  if (!fit) {
    if (!job.applied_on) return null;
    return (
      <>
        <p>You applied before this job was matched, so there is no score. It asked for:</p>
        {requirements.map((one) => (
          <p key={one.wording}>{one.wording}</p>
        ))}
      </>
    );
  }
  const order = Object.keys(LEVELS);
  const sorted = [...requirements].sort(
    (a, b) => order.indexOf(a.level) - order.indexOf(b.level) || a.importance.localeCompare(b.importance),
  );
  const notes = requirements.filter((one) => one.code_note).length;
  const gaps = requirements.some((one) => one.level === "gap");
  return (
    <>
      <div className="score">
        <Ring percent={fit.percent} levels={requirements.map((one) => one.level)} />
        <p className="dim">This much of the job is covered by your facts. It is not your chance of an interview.</p>
      </div>
      <Strip levels={requirements.map((one) => [one.importance, one.level])} big />
      <details>
        <summary>How the score is worked out</summary>
        <p>
          A strong match earns {fit.level_points.strong} point, a partial match {fit.level_points.partial} and a gap{" "}
          {fit.level_points.gap}. Must-haves count {fit.weights.must} times, nice-to-haves{" "}
          {fit.weights.nice === 1 ? "once" : `${fit.weights.nice} times`}.
        </p>
        <table>
          <thead>
            <tr>
              <th></th>
              <th>Strong</th>
              <th>Partial</th>
              <th>Gap</th>
              <th>Points</th>
            </tr>
          </thead>
          <tbody>
            {fit.rows.map((row) => (
              <tr key={row.importance}>
                <th>{IMPORTANCE[row.importance]}</th>
                <td>{row.strong}</td>
                <td>{row.partial}</td>
                <td>{row.gap}</td>
                <td>
                  {row.earned} of {row.possible}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          {fit.earned} of {fit.possible} points is {fit.percent}%.
        </p>
      </details>
      {notes > 0 && (
        <Note look="warn">
          {count(notes, "requirement")} worth a second look, because the app’s own check disagrees with Claude. The
          score uses the level shown.
        </Note>
      )}
      <div>
        {sorted.map((one, index) => (
          <Requirement key={one.id ?? index} one={one} />
        ))}
      </div>
      {gaps && !job.applied_on && (
        <Note action={<Button onClick={() => go("facts/add")}>Add missing work</Button>}>
          Have you done something listed as a gap? Add it as a fact and match again. If you haven’t, it stays a gap and
          won’t go on your resume.
        </Note>
      )}
    </>
  );
}

function Requirement({ one }) {
  return (
    <div className="requirement">
      <i className={one.level} />
      <div>
        <h3>{one.wording}</h3>
        <span className="dim small">
          {LEVELS[one.level]}, {IMPORTANCE[one.importance].toLowerCase()}
        </span>
        {one.explanation && <p className="small">{one.explanation}</p>}
        {one.evidence.map((line) => {
          const [code, ...words] = line.split("  "); // "F-001  Built a dashboard"
          return (
            <div className="evidence" key={line}>
              <b>{code}</b> {words.join("  ")}
            </div>
          );
        })}
        {one.missing && <p className="small">Not shown: {one.missing}</p>}
        {one.code_note && <p className="small second-look">{one.code_note}</p>}
        {one.job_text && one.job_text !== one.wording && (
          <details>
            <summary>What the post says</summary>
            <p className="original small">{one.job_text}</p>
          </details>
        )}
      </div>
    </div>
  );
}

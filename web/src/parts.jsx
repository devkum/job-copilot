// The small pieces that every screen is built from.
import { useEffect, useRef, useState } from "react";
import { useApp } from "./hooks.js";
import { IMPORTANCE, LEVELS } from "./words.js";

const DRAWINGS = {
  logo: "M12 3l9 18l-9-5l-9 5z",
  menu: "M4 7h16M4 12h16M4 17h16",
  home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
  find: "M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14M16 16l5 5",
  tracker: "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
  facts: "M5 4h14v16H5zM8.5 9l1.5 1.5L13 8M8.5 15h7",
  resume: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  answers: "M4 5h16v11H9l-5 4z",
  costs: "M4 20V10M10 20V4M16 20v-7M21 20H3",
  settings:
    "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 0 0 0-5M9 14.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 0 0 0-5",
  next: "M9 5l7 7l-7 7",
  back: "M15 5l-7 7l7 7",
  x: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  ok: "M5 12.5l4.5 4.5L19 7",
};

export function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={DRAWINGS[name]} />
    </svg>
  );
}

// "main" is the one coloured button that a screen wants you to press, "ghost" has no border.
export function Button({ look = "", children, ...rest }) {
  return (
    <button type="button" className={`button ${look}`} {...rest}>
      {children}
    </button>
  );
}

// A link to another website. Anything that isn't an ordinary web address is shown without a link.
export function OutLink({ to, children, look = "" }) {
  if (!/^https?:\/\//i.test(to || "")) return null;
  return (
    <a className={`button ${look}`} href={to} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

export function Field({ label, help, children, wide }) {
  return (
    <label className={wide ? "field wide" : "field"}>
      <span className="label">{label}</span>
      {children}
      {help && <span className="dim small">{help}</span>}
    </label>
  );
}

export const Tag = ({ look = "", children }) => <span className={`tag ${look}`}>{children}</span>;
export const Problem = ({ text }) =>
  text ? (
    <p className="problem" role="alert">
      {text}
    </p>
  ) : null;
export const Loading = ({ problem }) => (problem ? <Problem text={problem} /> : <p className="dim">Loading…</p>);

// A box with a message on the left and buttons on the right.
export function Note({ look = "", children, action }) {
  return (
    <div className={`note ${look}`}>
      <div>{children}</div>
      {action && <div className="buttons">{action}</div>}
    </div>
  );
}

// What a post says about visas. No tag means that the app found nothing about it, so it is unknown.
export const VISA = {
  no: ["warn", "No visa sponsorship"],
  "right to work": ["warn", "Right to work needed"],
  yes: ["accent", "Mentions visa support"],
};
export const VisaTag = ({ note }) => (note ? <Tag look={VISA[note.says][0]}>{VISA[note.says][1]}</Tag> : null);
export const VisaNote = ({ note }) =>
  note ? <span className="dim small">The post says: “{note.sentence}”</span> : null;

// Rounded filter buttons. options is a list of [value, words].
export function Chips({ label, options, value, onChange }) {
  return (
    <div className="chips" role="group" aria-label={label}>
      {options.map(([option, words]) => (
        <button
          type="button"
          key={option}
          className={value === option ? "on" : ""}
          aria-pressed={value === option}
          onClick={() => onChange(option)}
        >
          {words}
        </button>
      ))}
    </div>
  );
}

export function Tabs({ options, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {options.map(([option, words]) => (
        <button
          type="button"
          key={option}
          role="tab"
          aria-selected={value === option}
          className={value === option ? "on" : ""}
          onClick={() => onChange(option)}
        >
          {words}
        </button>
      ))}
    </div>
  );
}

// A window on top of the screen. The browser's own <dialog> handles the Esc key and keeps the focus inside.
export function Dialog({ title, onClose, children }) {
  const box = useRef(null);
  useEffect(() => {
    if (!box.current.open) box.current.showModal();
  }, []);
  return (
    <dialog
      ref={box}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="head">
        <h2>{title}</h2>
        <button type="button" className="x" aria-label="Close" onClick={onClose}>
          <Icon name="x" />
        </button>
      </div>
      {children}
    </dialog>
  );
}

// A box where you collect several words, such as job titles. Enter or a comma adds one, and suggestions add with a click.
export function TagInput({ label, help, values, onChange, suggestions = [], placeholder }) {
  const [text, setText] = useState("");
  const has = (word) => values.some((value) => value.toLowerCase() === word.toLowerCase());
  function add(word) {
    const clean = word.trim().replace(/\s+/g, " ");
    if (clean && !has(clean)) onChange([...values, clean]);
    setText("");
  }
  return (
    <div className="field">
      <label className="field">
        <span className="label">{label}</span>
        <input
          value={text}
          placeholder={placeholder}
          onChange={(event) => setText(event.target.value)}
          onBlur={() => add(text)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add(text);
          }}
        />
      </label>
      <div className="picks">
        {values.map((value) => (
          <button
            type="button"
            className="pick on"
            key={value}
            aria-label={`Remove ${value}`}
            onClick={() => onChange(values.filter((other) => other !== value))}
          >
            {value} <Icon name="x" />
          </button>
        ))}
        {suggestions
          .filter((word) => !has(word))
          .map((word) => (
            <button type="button" className="pick" key={word} aria-label={`Add ${word}`} onClick={() => add(word)}>
              <Icon name="plus" /> {word}
            </button>
          ))}
      </div>
      {help && <span className="dim small">{help}</span>}
    </div>
  );
}

// --- How well a job fits ---------------------------------------------------------------------

const ORDER = ["strong", "partial", "gap"];

// One block for each requirement. Must-haves are three times as wide, because they count three times as much.
export function Strip({ levels, big }) {
  const sorted = [...levels].sort((a, b) => ORDER.indexOf(a[1]) - ORDER.indexOf(b[1]));
  const number = (level) => levels.filter((one) => one[1] === level).length;
  return (
    <div
      className={big ? "strip big" : "strip"}
      role="img"
      aria-label={`${number("strong")} strong, ${number("partial")} partial, ${number("gap")} gaps`}
    >
      {sorted.map(([importance, level], index) => (
        <i
          key={index}
          className={level || "gap"}
          style={{ flex: importance === "must" ? 3 : 1 }}
          title={`${IMPORTANCE[importance]}: ${LEVELS[level] || "Not matched yet"}`}
        />
      ))}
    </div>
  );
}

// The score as a ring, with how many requirements are strong, partial and gaps.
export function Ring({ percent, levels }) {
  const number = (level) => levels.filter((one) => one === level).length;
  return (
    <div className="ring">
      <svg viewBox="0 0 120 120" role="img" aria-label={`${percent}% of this job is covered by your facts`}>
        <circle cx="60" cy="60" r="50" />
        {percent > 0 && (
          <circle className="part" cx="60" cy="60" r="50" pathLength="100" strokeDasharray={`${percent} 100`} />
        )}
        <text x="60" y="68">
          {percent}%
        </text>
      </svg>
      <ul>
        {ORDER.map((level) => (
          <li key={level}>
            <i className={level} /> {LEVELS[level]} <b>{number(level)}</b>
          </li>
        ))}
      </ul>
    </div>
  );
}

// The fit of one job in a list, or what still has to happen before there is one.
export function Fit({ job }) {
  if (job.fit !== null)
    return (
      <div className="fit">
        <div>
          <strong>{job.fit}%</strong>
          {job.is_open && job.to_match > 0 && <Tag look="warn">Outdated</Tag>}
        </div>
        <Strip levels={job.levels} />
      </div>
    );
  if (!job.is_open) return <div />;
  return (
    <div className="dim small">
      {!job.checked ? "Details to check" : job.matched ? "Match to finish" : "Not matched yet"}
      {!job.matched && job.skills_asked > 0 && (
        <div title="How many of the tools and skills this post names are also in your approved facts. This check is free.">
          Skills found: {job.skills_shown} of {job.skills_asked}
        </div>
      )}
    </div>
  );
}

// --- Slow work in the background ----------------------------------------------------------------

// How a task is doing, or what went wrong with it.
export function TaskStatus({ kind }) {
  const { tasks, forgetTask } = useApp();
  const task = tasks[kind];
  if (task?.running)
    return (
      <div className="task" role="status">
        <span>{task.text}…</span>
        <progress value={task.done || undefined} />
      </div>
    );
  if (task?.problem)
    return (
      <div className="task" role="alert">
        <span className="problem">{task.problem}</span>
        <Button onClick={() => forgetTask(kind)}>OK</Button>
      </div>
    );
  return null;
}

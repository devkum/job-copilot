// The frame around every screen: the menu on the left (icons only while a job is open), messages at the bottom, and the things all screens share.
import { useEffect, useRef, useState } from "react";
import { get, send } from "./api.js";
import { AppContext, go, useAddress, useApp, useData } from "./hooks.js";
import { Icon, Note, TaskStatus } from "./parts.jsx";
import { capital, money } from "./words.js";
import Answers from "./screens/Answers.jsx";
import Costs from "./screens/Costs.jsx";
import Facts from "./screens/Facts.jsx";
import Find from "./screens/Find.jsx";
import Home from "./screens/Home.jsx";
import Resume from "./screens/Resume.jsx";
import Settings from "./screens/Settings.jsx";
import Tracker from "./screens/Tracker.jsx";

// address: [name in the menu, the screen]
const SCREENS = {
  home: ["Home", Home],
  find: ["Find jobs", Find],
  tracker: ["Tracker", Tracker],
  facts: ["Career facts", Facts],
  resume: ["Resumes", Resume],
  answers: ["Answer bank", Answers],
  costs: ["Costs", Costs],
  settings: ["Settings", Settings],
};
// The menu, in groups: [title, addresses]. The last group sits at the bottom.
const GROUPS = [
  ["", ["home"]],
  ["Jobs", ["find", "tracker"]],
  ["Me", ["facts", "resume", "answers"]],
  ["", ["costs", "settings"]],
];

export default function App() {
  const [version, setVersion] = useState(0); // goes up by one after every change, so the screens get fresh data
  const [message, setMessage] = useState(null); // { text, button, onClick }
  const [tasks, setTasks] = useState({}); // slow work on the server, by kind. See api/tasks.py
  const whenDone = useRef({}); // what to do once a task has finished, by kind

  const refresh = () => setVersion((number) => number + 1);
  const say = (text, button, onClick) => setMessage({ text, button, onClick });

  // Messages go away by themselves.
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(null), message.button ? 8000 : 4000);
    return () => clearTimeout(timer);
  }, [message]);

  // --- Tasks ---
  const loadTasks = () => get("/tasks").then(setTasks, () => {});
  useEffect(() => {
    loadTasks();
  }, []);

  async function startTask(address, body, onDone) {
    const task = await send(address, body);
    whenDone.current[task.kind] = onDone;
    setTasks((all) => ({ ...all, [task.kind]: { ...task, running: true } }));
  }

  async function forgetTask(kind) {
    await send(`/tasks/${kind}/forget`).catch(() => {});
    setTasks(({ [kind]: _gone, ...rest }) => rest);
  }

  // While something is running, ask once a second how far it is.
  const running = Object.keys(tasks).filter((kind) => tasks[kind].running);
  const runningNames = running.join();
  useEffect(() => {
    if (!runningNames) return;
    const timer = setInterval(async () => {
      for (const kind of runningNames.split(",")) {
        let task;
        try {
          task = await get(`/tasks/${kind}`);
        } catch {
          return; // the server didn't answer. Try again in a second
        }
        if (task?.running) {
          setTasks((all) => ({ ...all, [kind]: task }));
          continue;
        }
        const onDone = whenDone.current[kind];
        delete whenDone.current[kind];
        if (task && !task.problem) onDone?.(task.result);
        await loadTasks();
        refresh();
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [runningNames]);

  const shared = { version, refresh, say, tasks, startTask, forgetTask };
  return (
    <AppContext value={shared}>
      <Frame message={message} clearMessage={() => setMessage(null)} tasks={tasks} />
    </AppContext>
  );
}

function Frame({ message, clearMessage, tasks }) {
  const [name, ...rest] = useAddress();
  const { data: menu, problem } = useData("/menu");
  const [menuOpen, setMenuOpen] = useState(false); // on a phone the menu hides behind a button
  const open = SCREENS[name] ? name : "home";
  const Screen = SCREENS[open][1];
  const badges = { home: menu?.due, facts: menu?.changes };
  const inJob = open === "tracker" && Boolean(rest[0]);

  return (
    <div className={`app ${inJob ? "in-job" : ""} ${menuOpen ? "menu-open" : ""}`}>
      <header className="phone-bar">
        <button
          type="button"
          className="x"
          aria-label="Menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(!menuOpen)}
        >
          <Icon name={menuOpen ? "x" : "menu"} />
        </button>
        <b>Job Copilot</b>
      </header>
      <nav className="side" aria-label="Main">
        <div className="brand">
          <Icon name="logo" />
          <span>Job Copilot</span>
        </div>
        {GROUPS.map(([title, addresses]) => (
          <div className="group" key={addresses[0]}>
            {title && <span className="group-title">{title}</span>}
            {addresses.map((address) => (
              <button
                type="button"
                key={address}
                className={address === open ? "nav on" : "nav"}
                aria-current={address === open ? "page" : undefined}
                title={inJob ? SCREENS[address][0] : undefined}
                onClick={() => {
                  setMenuOpen(false);
                  go(address);
                }}
              >
                <Icon name={address} />
                <span>{SCREENS[address][0]}</span>
                {badges[address] > 0 && <b>{badges[address]}</b>}
              </button>
            ))}
          </div>
        ))}
        {menu && <ModelChoice menu={menu} />}
      </nav>

      <main className="view">
        {problem && (
          <div className="page-top">
            <Note look="warn">{problem}</Note>
          </div>
        )}
        {menu && !menu.has_key && (
          <div className="page-top">
            <Note look="warn">
              Claude is not connected yet. Put your API key in the file named .env in the app’s folder, then start the
              app again. You can already add facts and answers by hand.
            </Note>
          </div>
        )}
        <Screen key={open} address={rest} hasKey={Boolean(menu?.has_key)} />
      </main>

      <div className="messages">
        {Object.keys(tasks).map((kind) => (
          <TaskStatus key={kind} kind={kind} />
        ))}
        {message && (
          <div className="toast" role="status">
            {message.text}
            {message.button && (
              <button
                type="button"
                onClick={() => {
                  clearMessage();
                  message.onClick();
                }}
              >
                {message.button}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ModelChoice({ menu }) {
  const { refresh, say } = useApp();
  // "Haiku 5.5 (cheapest)" gives "Cheapest"
  const price = capital(menu.models.find((model) => model.id === menu.model)?.name.match(/\((.+)\)/)?.[1] || "");
  const pick = (event) => send("/model", { model: event.target.value }).then(refresh, (error) => say(error.message));
  return (
    <div className="model">
      <label className="field">
        <span className="dim small">Claude model</span>
        <select value={menu.model} onChange={pick} title="Used for everything from the next click on">
          {menu.models.map((model) => (
            <option key={model.id} value={model.id}>
              {model.name.split(" (")[0]}
            </option>
          ))}
        </select>
      </label>
      <span className="dim small">{price}</span>
      <span className="dim small">
        Today: {money(menu.spent)} of {money(menu.limit)}
      </span>
    </div>
  );
}

// The window for adding jobs: one job by link or text, or several in one paste.
import { useEffect, useRef, useState } from "react";
import { go, useAction, useApp, useRemembered } from "../hooks.js";
import { Button, Dialog, Field, Note, OutLink, Problem, Tabs, TaskStatus } from "../parts.jsx";
import { count } from "../words.js";

const SITES =
  "For Hiring Cafe, Greenhouse, Lever and Ashby the link is enough. For other sites, such as LinkedIn, paste the text.";

export default function AddJobs({ onClose, hasKey }) {
  const [mode, setMode] = useRemembered("add.mode", "one");
  // Reading takes a while. If you close this window meanwhile, the app shouldn't pull you to another screen.
  const stillOpen = useRef(true);
  useEffect(() => {
    stillOpen.current = true;
    return () => {
      stillOpen.current = false;
    };
  }, []);
  const props = { onClose, hasKey, stillOpen };
  return (
    <Dialog title="Add jobs" onClose={onClose}>
      <Tabs
        value={mode}
        onChange={setMode}
        options={[
          ["one", "One job"],
          ["several", "Several jobs"],
        ]}
      />
      {!hasKey && <Note look="warn">Reading a job needs your Claude API key.</Note>}
      {mode === "one" ? <OneJob {...props} /> : <SeveralJobs {...props} />}
    </Dialog>
  );
}

function OneJob({ onClose, hasKey, stillOpen }) {
  const { startTask, tasks, say } = useApp();
  const { act, problem } = useAction();
  const [link, setLink] = useRemembered("add.link", "");
  const [text, setText] = useRemembered("add.text", "");
  const [repeat, setRepeat] = useState(null); // { job_id, message } when you already have this job
  const busy = tasks["read-job"]?.running;

  function open(id) {
    setLink("");
    setText("");
    onClose();
    go(`tracker/${id}`);
  }
  const read = (save_anyway) =>
    act(() => {
      setRepeat(null);
      return startTask("/jobs/read", { link, text, save_anyway }, (result) => {
        if (result.repeat) {
          setRepeat(result.repeat);
          if (!stillOpen.current) say(result.repeat.message);
        } else if (stillOpen.current) open(result.job_id);
        else {
          setLink("");
          setText("");
          say("Job saved", "Open it", () => go(`tracker/${result.job_id}`));
        }
      });
    });
  const edit = (set) => (event) => {
    set(event.target.value);
    setRepeat(null);
  };

  return (
    <>
      <Field label="Link to the job">
        <input autoFocus value={link} placeholder="https://" disabled={busy} onChange={edit(setLink)} />
      </Field>
      <Field label="Job post" help={SITES}>
        <textarea
          rows="7"
          value={text}
          placeholder="Open the job page, copy all of its text and paste it here"
          disabled={busy}
          onChange={edit(setText)}
        />
      </Field>
      <Problem text={problem} />
      <TaskStatus kind="read-job" />
      {repeat ? (
        <Note
          look="warn"
          action={
            <>
              <Button onClick={() => open(repeat.job_id)}>Open the saved one</Button>
              <Button onClick={() => read(true)}>Save this one too</Button>
            </>
          }
        >
          {repeat.message}
        </Note>
      ) : (
        <Button look="main" disabled={!hasKey || busy || !(link.trim() || text.trim())} onClick={() => read(false)}>
          Read this job
        </Button>
      )}
    </>
  );
}

function SeveralJobs({ onClose, hasKey, stillOpen }) {
  const { startTask, forgetTask, tasks, say } = useApp();
  const { act, problem } = useAction();
  const [paste, setPaste] = useRemembered("add.paste", "");
  // The posts with your ticks and corrections. Until you change something, they are as the server found them.
  const [edited, setEdited] = useRemembered("add.posts", null);
  const found = tasks["split-paste"]?.result;
  const posts = edited || found?.posts;

  if (!posts) {
    const busy = tasks["split-paste"]?.running;
    return (
      <>
        <Field
          label="Links, one on each line, or the text of several job pages one after another"
          help={`${SITES} To keep a job’s link, put it on the line above its text.`}
        >
          <textarea
            rows="10"
            value={paste}
            disabled={busy}
            placeholder={"https://...\nhttps://..."}
            onChange={(event) => setPaste(event.target.value)}
          />
        </Field>
        <Problem text={problem} />
        <TaskStatus kind="split-paste" />
        <Button
          look="main"
          disabled={!hasKey || busy || !paste.trim()}
          onClick={() => act(() => startTask("/jobs/split", { text: paste }))}
        >
          Find the jobs
        </Button>
      </>
    );
  }

  const busy = tasks["save-jobs"]?.running;
  const ticked = (post) => post.ticked ?? post.is_job;
  const chosen = posts.filter((post) => ticked(post) && post.text.trim());
  const waiting = posts.filter((post) => ticked(post) && !post.text.trim());
  const change = (index, fields) => setEdited(posts.map((post, at) => (at === index ? { ...post, ...fields } : post)));
  const back = () => {
    setEdited(null);
    forgetTask("split-paste");
  };
  const save = () =>
    act(() =>
      startTask("/jobs/save-posts", { posts: chosen }, (result) => {
        const left = [...result.left, ...waiting];
        setEdited(left.length ? left.map((post) => ({ ...post, ticked: true })) : null);
        if (left.length === 0) {
          setPaste("");
          if (stillOpen.current) onClose();
        }
        say(`${count(result.saved, "job")} saved` + (left.length ? `, ${left.length} not saved yet` : ""));
      }),
    );

  return (
    <>
      <p className="dim">
        Check that every job you pasted is here and holds one whole post. Untick any you don’t want.
      </p>
      {posts.map((post, index) => (
        <div className="post" key={index}>
          <label className="check">
            <input
              type="checkbox"
              checked={ticked(post)}
              disabled={busy}
              onChange={() => change(index, { ticked: !ticked(post) })}
            />
            <h3>{post.title}</h3>
          </label>
          {!post.is_job && <p className="dim small">This doesn’t look like a job. Tick it if it is one.</p>}
          <Problem text={post.problem} />
          {post.to_paste ? (
            <>
              <textarea
                rows="4"
                aria-label={`Text of ${post.title}`}
                placeholder="Paste the text of this job here"
                value={post.text}
                disabled={busy}
                onChange={(event) => change(index, { text: event.target.value })}
              />
              <OutLink to={post.link}>Open the job page</OutLink>
            </>
          ) : (
            <details>
              <summary>Text ({post.text.split(/\s+/).length} words)</summary>
              <p className="original small">{post.text}</p>
            </details>
          )}
          <input
            aria-label={`Link of ${post.title}`}
            placeholder="Link (optional)"
            value={post.link}
            disabled={busy}
            onChange={(event) => change(index, { link: event.target.value })}
          />
        </div>
      ))}
      {found?.other?.length > 0 && (
        <details>
          <summary>Other lines, not part of any job</summary>
          <p className="original small">{found.other.join("\n\n")}</p>
        </details>
      )}
      {waiting.length > 0 && (
        <p className="dim small">Still without text: {waiting.length}. They stay here until you paste it.</p>
      )}
      <Problem text={problem} />
      <TaskStatus kind="save-jobs" />
      <div className="buttons">
        <Button look="main" disabled={!hasKey || busy || !chosen.length} onClick={save}>
          Read and save {chosen.length}
        </Button>
        <Button disabled={busy} onClick={back}>
          Go back
        </Button>
      </div>
    </>
  );
}

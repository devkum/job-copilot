# Job Copilot

An app for your own job search. The aim is to turn a job description into a truthful, tailored resume and keep track of applications. It is being built in steps, and runs only on your own PC with your own Claude API key.

The rule behind it: **Claude proposes, code checks, you approve.** Every resume bullet will have to point to a fact you approved.

## What works now (steps 1 and 2 of 6)

| Page | What it does |
|---|---|
| Home | Reads your resume into draft facts, holds contact details, makes backups |
| Jobs | Turns a pasted job post into requirements, shows which of your facts support each one, and works out a fit score |
| Career facts | Check, edit, approve, add or remove facts, jobs and skills |
| Quick add | Turns a rough note, document or public GitHub repo into draft facts, after asking you questions |
| Resume review | Points out weak bullets and asks a question to fix each one |
| Answer bank | Keeps your answers to questions that application forms repeat |

Next come tailoring, Word export, then applying and tracking.

## Set it up (once)

You need Python 3.11 or newer, git and a [Claude API key](https://platform.claude.com). These commands are for Windows. On Mac or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`, and `cp` instead of `copy`. In VS Code, open **Terminal > New Terminal** in the folder where you keep projects, and run these one at a time:

```powershell
git clone https://github.com/devkum/job-copilot.git
cd job-copilot
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Open `.env` and replace `your-key-here` with your Claude API key. Then check it:

```powershell
.venv\Scripts\python check_setup.py
```

## Start the app

```powershell
.venv\Scripts\python -m streamlit run app.py
```

It opens at http://localhost:8501. Press Ctrl+C in the terminal to stop it.

To try it without your own details, upload `examples/sample_resume.txt`, approve the facts, then paste the text of `examples/sample_job.txt` on the Jobs page. The person and the company are made up.

To get a newer version later: `git pull`, then run the `pip install` line again.

## Your data

- Your database and uploaded files stay in the `data` folder on your PC. Git ignores that folder and `.env`, so they never go to GitHub.
- Matching a job sends Claude your approved facts and their notes, along with the job's requirements.
- Text you ask Claude to work on is sent to the Claude API, with email addresses and phone numbers removed first. Your name, employers and everything else in the resume are sent. Answers in the answer bank are not.
- The app keeps a record of what each Claude call cost, but not of the text.
- To restore a backup, stop the app, unzip it, and copy `job_copilot.db` and `uploads` into the `data` folder.

## Cost

The app shows today's spending in the sidebar and stops calling Claude at $1.00 a day. The limit and the model are in `config.py`.

## How the code is organised

| Folder or file | What is in it |
|---|---|
| `app.py` | The menu, and nothing else |
| `config.py` | Every setting |
| `pages/` | The screens. They show things and collect clicks |
| `career/` | The real work: reading files, saving facts, checks, review, quick add, answers |
| `jobs/` | Reading job posts, matching them with your facts, and the fit score |
| `ai/` | The only code that calls Claude, plus its prompts in plain text files |
| `db/` | The database tables |
| `tests/` | Automatic checks |

Three files are worth reading first: `career/checks.py`, which catches invented numbers and tools, `career/resume_reader.py`, which shows how a resume becomes facts without Claude rewording them, and `jobs/matching.py`, which shows how Claude's judgement and the code's checks combine into a score.

## The fit score

Claude labels each requirement strong, partial or gap, and has to cite your approved facts. Code rejects citations that don't exist, looks for named skills and years of experience itself, and does the arithmetic. Strong earns 1 point, partial 0.5 and gap 0; must-haves weigh 3 and nice-to-haves 1. You can change these in `config.py`. The score shows how much of the job your facts cover. It is not your chance of an interview.

## Run the tests

```powershell
.venv\Scripts\python -m pytest
```

They use a pretend Claude and a temporary database, so they are free and never touch your data.

## Licence

MIT. You can use, change and share this code as long as you keep the copyright notice.

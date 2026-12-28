# Job Copilot

An app for your own job search. The aim is to turn a job description into a truthful, tailored resume and keep track of applications. It is being built in steps, and runs only on your own PC with your own Claude API key.

The rule behind it: **Claude proposes, code checks, you approve.** Every resume bullet will have to point to a fact you approved.

## What works now (step 1 of 6)

| Page | What it does |
|---|---|
| Home | Reads your resume into draft facts, holds contact details, makes backups |
| Career facts | Check, edit, approve, add or remove facts, jobs and skills |
| Quick add | Turns a rough note, document or public GitHub repo into draft facts, after asking you questions |
| Resume review | Points out weak bullets and asks a question to fix each one |
| Answer bank | Keeps your answers to questions that application forms repeat |

Next come job matching, tailoring, Word export, then applying and tracking.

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

To try it without your own details, upload `examples/sample_resume.txt`. The person in it is made up.

To get a newer version later: `git pull`, then run the `pip install` line again.

## Your data

- Your database and uploaded files stay in the `data` folder on your PC. Git ignores that folder and `.env`, so they never go to GitHub.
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
| `ai/` | The only code that calls Claude, plus its prompts in plain text files |
| `db/` | The database tables |
| `tests/` | Automatic checks |

Two files are worth reading first: `career/checks.py`, which catches invented numbers and tools, and `career/resume_reader.py`, which shows how a resume becomes facts without Claude rewording them.

## Run the tests

```powershell
.venv\Scripts\python -m pytest
```

They use a pretend Claude and a temporary database, so they are free and never touch your data.

## Licence

MIT. You can use, change and share this code as long as you keep the copyright notice.

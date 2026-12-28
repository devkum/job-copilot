# Job Copilot

An app for your own job search. The aim is to turn a job description into a truthful, tailored resume and keep track of applications. It is being built in steps, and runs only on your own PC with your own Claude API key.

The rule behind it: **Claude proposes, code checks, you approve.** Every resume bullet will have to point to a fact you approved.

## What works now (steps 1 to 3)

| Page | What it does |
|---|---|
| Home | Shows what needs you next, reads your resume or a newer version of it, holds contact details, makes backups |
| Find jobs | Searches Hiring Cafe and the job lists of companies you follow, and saves the jobs you tick to the tracker |
| Tracker | Turns one or many job links or pasted job posts into requirements, matches them with your facts, and follows each job from saved to offer |
| Career facts | Check, edit, approve, add or remove facts, jobs and skills, and decide on differences in a newer resume |
| Quick add | Turns a rough note, document or public GitHub repo into draft facts, after asking you questions |
| Resume review | Points out weak bullets and asks a question to fix each one |
| Answer bank | Keeps your answers to questions that application forms repeat |
| Costs | Shows what Claude cost and what caching saved, and sets the daily limit |

Next come tailoring, Word export, then help with filling in applications.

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

To try it without your own details, upload `examples/sample_resume.txt`, approve the facts, then paste the text of `examples/sample_job.txt` on the Tracker page. The person and the company are made up.

To get a newer version later: `git pull`, then run the `pip install` line again. If the database needs new columns, the app first puts a copy of it in `data/backups`, then adds them. Your data stays as it was.

## Finding jobs

A search asks [Hiring Cafe's official search for AI tools](https://hiringcafe.com/documentation/hiringcafe-claude-connector) once for each title and city, and reads the public job lists of the companies you follow on Greenhouse, Lever or Ashby. No account is needed and Claude isn't used, so it is free. The list to start with has companies that hire in India. You can change it on the page, and the cities in `config.py`.

LinkedIn and X are not read. LinkedIn's terms don't allow programs to read its pages, and X charges for every post. The page has buttons that open a search there in your browser instead.

## Your data

- Your database and uploaded files stay in the `data` folder on your PC. Git ignores that folder and `.env`, so they never go to GitHub.
- Matching a job sends Claude your approved facts and their notes, along with the job's requirements.
- A job search sends the site your job titles, cities, the days and the years of experience. Nothing about you is sent.
- Text you ask Claude to work on is sent to the Claude API, with email addresses and phone numbers removed first. Your name, employers and everything else in the resume are sent. Answers in the answer bank are not.
- The app keeps a record of what each Claude call cost, but not of the text.
- To restore a backup, stop the app, unzip it, and copy `job_copilot.db` and `uploads` into the `data` folder.

## Cost

The app uses Claude Haiku, the cheapest model, unless you pick another one in the sidebar. It shows today's spending there and stops calling Claude at $1.00 a day, which you can change on the Costs page. Four things keep the cost down:

- **Caching.** The instructions and your facts are the same for every job, so Claude rereads them at a tenth of the price or less when jobs follow within five minutes of each other.
- **Only what changed.** After you edit a fact, only the requirements it could affect are matched again.
- **Free checks first.** Repeats, links and named skills are checked by code before Claude is called.
- **The price first.** Matching shows a rough cost before you click.

## When your facts or resume change

Jobs you have applied to keep a copy of the match, the requirements and the resume you sent, and nothing changes that copy. Jobs you haven't applied to are marked "Not based on your newest facts" if the change could affect them, with one button to update them all.

## How the code is organised

| Folder or file | What is in it |
|---|---|
| `app.py` | The menu, and nothing else |
| `config.py` | Every setting |
| `screens/` | The screens. They show things and collect clicks |
| `career/` | The real work: reading files, saving facts, checks, review, quick add, answers |
| `jobs/` | Finding jobs on other sites, reading job posts, matching them with your facts, the fit score, and the tracker |
| `ai/` | The only code that calls Claude, plus its prompts in plain text files |
| `db/` | The database tables and saved settings |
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

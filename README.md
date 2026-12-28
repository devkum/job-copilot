# Job Copilot

An app for your own job search. The aim is to turn a job description into a truthful, tailored resume and keep track of applications. It is being built in steps, and runs only on your own PC with your own Claude API key.

The rule behind it: **Claude proposes, code checks, you approve.** Every resume bullet will have to point to a fact you approved.

## What works now

| Screen | What it does |
|---|---|
| Home | Shows what to do next, where your applications stand, upcoming interviews and the best jobs to apply to |
| Find jobs | Searches Hiring Cafe and the job lists of companies you follow, for any roles and places, and saves the jobs you tick |
| Tracker | A list or board of your jobs. Opening one shows six steps along the top: the job post, its details, the match, tailoring (not built yet), applying, and tracking what happens after |
| Career facts | Check, edit and approve facts, jobs and skills, decide on differences in a newer resume, and add new work |
| Resumes | Reads your main resume or a newer version, reviews it for weak bullets, and holds your contact details |
| Answer bank | Keeps your answers to questions that application forms repeat |
| Costs | Shows what Claude cost and what caching saved |
| Settings | Dark or light, the daily limit, and backups |

Next come tailoring, PDF export, then help with filling in applications.

## Set it up (once)

You need Python 3.11 or newer, git and a [Claude API key](https://platform.claude.com). In VS Code, open **Terminal > New Terminal** in the folder where you keep projects, and run:

```powershell
git clone https://github.com/devkum/job-copilot.git
```

## Start the app

On Windows, double-click `start.bat` in the `job-copilot` folder. The first time, it installs what the app needs and asks for your API key. Then the app opens in your browser at http://localhost:8600. Keep the black window open while you use it. Closing it stops the app.

On Mac or Linux, run this in the folder. Before the last line, open `.env` and put your key in it:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python app.py
```

To check your key without spending anything, run `.venv\Scripts\python check_setup.py`.

To try it without your own details, upload `examples/sample_resume.txt`, approve the facts, then paste the text of `examples/sample_job.txt` with Add jobs on the Tracker screen. The person and the company are made up.

To get a newer version later, close the app, run `git pull`, and start it again. If the database needs new columns, the app first puts a copy of it in `data/backups`, then adds them. Your data stays as it was.

## Finding jobs

A search asks [Hiring Cafe's official search for AI tools](https://hiringcafe.com/documentation/hiringcafe-claude-connector) once for each role and place, and reads the public job lists of the companies you follow on Greenhouse, Lever or Ashby. No account is needed and Claude isn't used, so it is free. The list to start with has companies that hire in India. You can search in any city or country.

**Companies you follow** on that screen takes names or careers links, one or many at a time, and saves them in your own database. Companies on Greenhouse, Lever or Ashby are read in full. Any other company is followed through Hiring Cafe, which gives at most one job per company for each role and place.

**Remove** takes a job out of the results with a reason, and later searches leave it out. Results also show the pay when the site gives it, and the sentence where a post mentions visas or the right to work. That is a plain word search. No note means the app found nothing, so ask the employer.

LinkedIn and X are not read. LinkedIn's terms don't allow programs to read its pages, and X charges for every post. The screen has buttons that open a search there in your browser instead.

## Your data

- Your database and uploaded files stay in the `data` folder on your PC. Git ignores that folder and `.env`, so they never go to GitHub.
- Matching a job sends Claude your approved facts and their notes, along with the job's requirements.
- A job search sends the site your roles, places, the days and the years of experience. Nothing about you is sent.
- Text you ask Claude to work on is sent to the Claude API, with email addresses and phone numbers removed first. Your name, employers and everything else in the resume are sent. Answers in the answer bank are not.
- The app keeps a record of what each Claude call cost, but not of the text.
- To restore a backup, stop the app, unzip it, and copy `job_copilot.db` and `uploads` into the `data` folder.

## Cost

The app uses Claude Haiku, the cheapest model, unless you pick another one in the menu. It shows today's spending there and stops calling Claude at $1.00 a day, which you can change on the Costs screen. Four things keep the cost down:

- **Caching.** The instructions and your facts are the same for every job, so Claude rereads them at a tenth of the price or less when jobs follow within five minutes of each other.
- **Only what changed.** After you edit a fact, only the requirements it could affect are matched again.
- **Free checks first.** Repeats, links and named skills are checked by code before Claude is called.
- **The price first.** Matching shows a rough cost before you click.

## When your facts or resume change

Jobs you have applied to keep a copy of the match, the requirements and the resume you sent, and nothing changes that copy. Jobs you haven't applied to are marked "Not based on your newest facts" if the change could affect them, with one button to update them all.

## How the code is organised

| Folder or file | What is in it |
|---|---|
| `app.py`, `start.bat` | Start the app |
| `config.py` | Every setting |
| `web/src/` | The screens, written in React. They show things and collect clicks |
| `web/dist/` | The same screens, built into files that a browser can read |
| `api/` | The layer in between: the screens ask it for data and tell it what you clicked |
| `career/` | The real work: reading files, saving facts, checks, review, quick add, answers |
| `jobs/` | Finding jobs on other sites, reading job posts, matching them with your facts, the fit score, and the tracker |
| `ai/` | The only code that calls Claude, plus its prompts in plain text files |
| `db/` | The database tables and saved settings |
| `tests/` | Automatic checks |

A click travels like this: a screen in `web/src/screens` calls `send()` in `web/src/api.js`, a function in `api/` receives it, and that calls the code in `career/` or `jobs/` that does the work.

Three files are worth reading first: `career/checks.py`, which catches invented numbers and tools, `career/resume_reader.py`, which shows how a resume becomes facts without Claude rewording them, and `jobs/matching.py`, which shows how Claude's judgement and the code's checks combine into a score.

## Changing the screens

You only need this to change how the app looks. It needs [Node.js](https://nodejs.org) 22.12 or newer. In the `web` folder, run `npm install` once. After each change in `web/src`, run `npm run build`, and commit `web/dist` too. A test checks that you didn't forget.

While you work on a screen, `npm run dev` shows each change as soon as you save the file. The app has to be running as well.

## The fit score

Claude labels each requirement strong, partial or gap, and has to cite your approved facts. Code rejects citations that don't exist, looks for named skills and years of experience itself, and does the arithmetic. Strong earns 1 point, partial 0.5 and gap 0; must-haves weigh 3 and nice-to-haves 1. You can change these in `config.py`. The score shows how much of the job your facts cover. It is not your chance of an interview.

## Run the tests

```powershell
.venv\Scripts\python -m pytest
```

They use a pretend Claude and a temporary database, so they are free and never touch your data.

## Licence

The app's own code is MIT. You can use, change and share this code as long as you keep the copyright notice. The Figtree font in `web/dist` has its own licence, in `web/dist/figtree-licence.txt`.

---
description: "Proposed overnight run for the hosted console: jobs in order, rules for working unattended, and what stays with the user"
type: Backlog
about: "Portfolio-Manager"
---

# Overnight run

**Status: proposed on 2027-01-02, not agreed.** Nothing runs until the user says yes to the jobs, the night and what may go live. Approving this also approves plans [20-10](phases/20-remote-architecture/20-10-PLAN.md) and [20-08](phases/20-remote-architecture/20-08-PLAN.md) for the tasks listed here.

## The jobs, in order

Each is finished, tested and in its own pull request before the next starts. If the run stops early, whatever is done is still useful.

| # | Job | From | What the user finds in the morning |
|---|---|---|---|
| 1 | **A test copy of the whole site, with a made-up login.** The stand-in Supabase and a test account already exist in `portfolio-site`. Turn the one-off script of 2027-01-02 into saved tests: sign in, open every page, try to save and to refresh orders, log out | New, small | The checks they did by hand, done on every change |
| 2 | **Browser checks** for covered buttons, cut-off text, sideways scrolling, light scroll bars and page errors, at three sizes | 20-10, Task 1 | Proof that the checks fail on today's page |
| 3 | **Fix what they listed:** scroll bars, buttons and icons, dates on the slider | 20-10, Task 2 | Pictures before and after |
| 4 | **Phone layout:** stacked panels that collapse, a menu that can be tapped, a full-screen chart | 20-08, Tasks 1 and 2 | Pictures at phone and tablet size |
| 5 | **Interface rules** as a skill for this repo | 20-10, Task 3 | A short file to read |
| 6 | **A plan for the finance dashboard,** laid out for a phone first. Planning only | 20-04 | A plan to approve |

## What first looked like the user's job, and is not

| Check | How it is done without them |
|---|---|
| The view-only buttons on the site | A made-up account on the test copy |
| The site with the PC switched off | GitHub already runs the whole site on a machine that has never had the PC. It reads only from Supabase, and has no address for the PC to fall back on |
| The phone layout | A browser at phone size, with touch |
| Waking up after a sleep | Start the test copy from nothing, with Render's own settings and limits |

## What stays with the user

- Saying yes to merging and going live
- Whether it looks good
- One look on their real phone
- Their password and authenticator code
- Uploading any bank data, which needs its own yes

## Rules

- Work on branches. Push them and open pull requests, but **merge nothing and put nothing live.**
- Never start `app/start_console.py` or run `app/main.py` directly: with Gateway connected, that sends paper orders. Import `app.main` with `CONSOLE_READ_ONLY=1` and use a spare port.
- Leave the hourly task, the real Supabase project, Render and the OneDrive copy of this repo alone. Test against the stand-in server.
- This repo is public: no personal figures, account numbers or keys, and no pictures of the real portfolio. Pictures of real data stay on the PC.
- Use a separate worktree, so that the hourly task keeps reading a settled copy of this folder.
- Check the Claude limits before each job. **Stop at 95% of the weekly limit.**
- Keep `PROGRESS.md` in the worktree, outside Git, with a line at each step. A run that is cut off carries on from its last line.
- Never wait for an answer: choose the sensible option and write it down. After two real tries, note the problem and move on.
- Load `web-app-self-testing` and `frontend-design` first, then `figure-conventions` where a chart is touched.
- Finish with one report: what works, what does not, what was assumed, and three things to look at first.

## Timing

On 2027-01-02 at 16:00, 82% of the weekly Claude limit was used, and it resets on Monday 4 January at 15:00. What is left may not finish one project, and is unlikely to cover two.

- **Tonight:** jobs 1 to 3, as far as the limit allows.
- **Monday night, after the reset:** the rest here, and the rental app.

## Before going to bed

- Leave the PC on, signed in and plugged in, with the Claude app open.
- Keep Gateway logged in if the hourly data matters. The jobs do not need it.

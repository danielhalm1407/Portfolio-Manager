---
description: "The overnight run of 3 January 2027: jobs in order, rules for working unattended, and what stays with the user"
type: Backlog
about: "Portfolio-Manager"
---

# Overnight run

**Status: agreed with the user on 2027-01-02.** Runs from 00:05 to 08:00 on Sunday 3 January 2027. That yes also approves plans [20-10](phases/20-remote-architecture/20-10-PLAN.md), [20-08](phases/20-remote-architecture/20-08-PLAN.md) and [20-09](phases/20-remote-architecture/20-09-PLAN.md) for the tasks listed here. PAUL's own approvals and questions are skipped during the run, and its record-keeping is not.

## How it runs

A scheduled task starts a **fresh session every hour**. Each session does the **next one job** that is not done, then stops, so no job pays for the history of the last. Each start does this, in order:

1. Outside 00:00 to 08:00 on 3 January 2027, do nothing, apart from the practice below.
2. Read `C:/Users/Admin/Repos/_overnight/PROGRESS.md`. If it says `FINISHED`, stop.
3. If its last line is less than 45 minutes old and does not say `JOB DONE`, another session is at work: stop.
4. Check the Claude limits with `get_usage`. At 95% of the weekly limit or above, write the report if there is none, then `FINISHED`, and stop.
5. Take the first job without a `JOB DONE` line, or carry on with one that was cut off. Look at `git status` first and keep half-done work.
6. Write a line with the time at every step, and at least every 20 minutes.
7. When the job passes its checks: commit, push its branch, open or update its pull request, and write `JOB DONE n`.

## The jobs, in order

Interface first, then the finance dashboard (user, 2027-01-02).

| # | Job | From | Where |
|---|---|---|---|
| 1 | **Browser checks** for covered buttons, cut-off text, sideways scrolling, light scroll bars and page errors, at three sizes. They must fail on today's page | 20-10, Task 1 | `Portfolio-Manager`, branch `overnight/ui` |
| 2 | **Fix what the user listed:** scroll bars, buttons and icons, dates on the slider | 20-10, Task 2 | The same branch, its own commit |
| 3 | **Phone layout:** stacked panels that collapse, a menu that can be tapped, a full-screen chart | 20-08, Tasks 1 and 2 | The same branch, its own commit |
| 4 | **Phone summary:** the portfolio's value and return as a headline, then the five largest themes, above the chart | 20-09, Tasks 1 and 2 | The same branch, its own commit |
| 5 | **Interface rules** as a short skill in this repo, written from what jobs 1 to 4 taught | 20-10, Task 3 | The same branch, its own commit |
| 6 | **Finance dashboard as a page of the site,** called Finances, beside Themes, Calls and Conviction. The Console stays the page that opens first | 20-04 | Branches `overnight/finance` in `finance-master-tracker`, `portfolio-site` and `Portfolio-Manager`, the last one cut from `overnight/ui` |
| 7 | **Saved tests of the whole site** with a made-up login: sign in, open every page, be refused when saving or refreshing orders, log out | New, small | `portfolio-site`, branch `overnight/site-tests` |
| 8 | **Map of holdings** at the bottom of the phone layout. Only if job 6 is done | 20-09, Task 3 | `Portfolio-Manager`, branch `overnight/holdings-map`, cut from `overnight/ui` |

### Job 6, in more detail

The interface branch must be committed and pushed first. If the finance work goes wrong, the interface work is safe.

1. Write a short `20-04-PLAN.md` first. It counts as approved if it adds nothing beyond this.
2. **Mount it, do not rebuild it.** It is a Dash app too. Serve it at `/finances/` from `hosted/server.py`, behind the same login, as a second app beside the console. One process, for memory.
3. **View only.** On the site, nothing writes to the workbook, and Reload and the category editor are refused with the same words as the console.
4. **Its code** lives in a private repo that Render cannot read. Copy `app/` and `src/fin_utils1/` into `portfolio-site` with a small script that records the commit it came from. Code only, never `data/`.
5. **The menu:** the console is in a public repo, so its Finances link shows only when the site sets `FINANCES_URL`. Nothing about the finances themselves goes in that repo.
6. **Look and phone layout:** the same rules, checks and menu as jobs 1 to 5.
7. **Invented numbers only** (`--sample`, and the test fixture). Prepare the list of files the publisher would send, with the same refusal of bank details, but **do not upload, and do not add it to the real hourly task.** Uploading real bank data needs the user's own yes, after they see the list.
8. Keep the memory check under 380 MB with both apps loaded. If it goes over, stop there and report the numbers.

## Not tonight

- **20-03, the refresh button.** Soon after: the user wants it next.
- **20-02, saving from the site.** Low priority (user): scores, summaries and views can wait.
- Merging, going live, and any upload of bank data.

## What first looked like the user's job, and is not

| Check | How it is done without them |
|---|---|
| The view-only buttons on the site | A made-up account on the test copy (job 7) |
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
- Work only in the worktrees under `C:/Users/Admin/Repos/_overnight/`. The folders beside them feed the hourly task and the user's own windows: leave them alone.
- Spend little: write Playwright scripts that report in text, save pictures to files, and open only the few that matter. Do not drive a browser step by step, start subagents or read whole files without need.
- Check the Claude limits before each job. **Stop at 95% of the weekly limit.**
- Never wait for an answer: choose the sensible option and write it down. After two real tries, note the problem and move on.
- Load `web-app-self-testing` and `frontend-design` first, then `figure-conventions` where a chart is touched.
- The report is `C:/Users/Admin/Repos/_overnight/REPORT.md`, with pictures beside it, updated at the end of every job: what works, what does not, what was assumed, and three things to look at first.

## Practice

Any start before midnight does only this, once, in about five minutes, to find anything that asks for permission. Write `PRACTICE` and what happened in `PROGRESS.md`, then `PRACTICE DONE`. A real start ignores those lines.

1. Read this file. Load `web-app-self-testing` and `frontend-design`.
2. In each of the three worktrees, show the branch and make sure it is clean.
3. Run one small test file in `Portfolio-Manager` and one in `portfolio-site`.
4. Open the console on port 8071, view only, with Playwright and Edge. Save one picture to `_overnight`.
5. Make a small text file on `overnight/ui`, commit it, undo the commit with `git revert`, and push nothing.
6. Read the Claude limits.

## Limits

On 2027-01-02 at 16:00, 82% of the weekly Claude limit was used. It resets on Monday 4 January at 15:00. The run may stop early. The rental app waits until after the reset.

## Before going to bed

- Leave the PC on, signed in and plugged in, with the Claude app open.
- Keep Gateway logged in if the hourly data matters. The jobs do not need it.

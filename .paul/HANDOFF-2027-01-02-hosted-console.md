---
description: "Handoff: phase 20 replanned around Render and Supabase, with IB Gateway staying on the home PC; next is a short round of ideas, the user's approval, then plan 20-01"
type: Handoff
about: "Portfolio-Manager"
---

# Handoff, 2027-01-02: the hosted console

## Start here

1. Read [plan 20-01](phases/20-remote-architecture/20-01-PLAN.md), then [CONTEXT.md, section 5a](phases/20-remote-architecture/CONTEXT.md), which covers orders from the hosted site.
2. Go through the open questions below with the user, a few at a time, and update the plan with the answers.
3. Get the user's explicit approval of the plan. They said they were "generally happy" with the direction, but have not approved the plan itself. Nothing is built.
4. Merge the open pull requests once the user agrees, then start Task 1.

## What the user wants

- Everything hosted remotely except IB Gateway. Gateway stays on a home PC that is always on, with someone at home to help if it needs hands-on attention.
- The existing dashboard on Render, rather than new pages on Vercel.
- The data and login in Supabase, and the site's code in a new private repo.
- Trading from the hosted site later, paper account first.
- To build now rather than wait.

## Where things are

| Piece | State |
|---|---|
| Plan 20-01: view-only site, 7 tasks | Written, awaiting approval |
| Home PC | Console, finance dashboard, tests, Whisper and ffmpeg all work. Gateway answers on port 7497 with the paper account |
| Claude Code command line on the PC | Installed. It was not signed in when last checked, so scoring would fail; check with `claude auth status` |
| 13 new calls, 28 December to 1 January | Pulled, not scored. The user asked to wait |
| Personal portfolio files | Local, and in the private data repo under `personal/`. `sync_private_data.py` restores them once its pull request is merged |

**Open pull requests, all able to merge:**
- Portfolio-Manager 27 (README: install and host the dashboard), 28 (Add calls page), 29 (this plan and handoff) and 31 (sync for the personal portfolio).
- Portfolio-Manager-data 1 (setup finds the TWS API folder).
- finance-master-tracker 2 (restart script works on both computers).

## Open questions to work through

1. **Memory.** The console used 319 to 384 MB in tests and Render's free plan has 512 MB. If it does not fit after trimming, is $25 a month acceptable, or should another host be tried?
2. **Freshness.** Is hourly publishing enough, or should a refresh button (20-03) come sooner?
3. **Phone use.** The console is laid out for a wide screen. Which pages matter on a phone, and do they need their own layout?
4. **Finances.** May real bank data go into Supabase at all? This must be settled before 20-04.
5. **Orders.** Should the site only approve suggested orders, or also allow a manual one? Should the daily rebalance keep sending by itself, or wait for approval?
6. **Gateway login.** Who approves the weekly login, and can it be done away from home? Test it once.
7. **Spending.** How much is worth putting into hosting or compute, compared with a new PC? The current one has 6 cores, 16 GB of memory and Windows 10. It is enough for this plan.

## What only the user can do

Task 2: create the private repo `portfolio-site`, create the Supabase project with sign-up off, and make the three logins. Write the step-by-step guide first. Passwords never go in chat or a repo.

## Rules that keep biting

- **Starting the console sends paper orders** at once if Gateway is connected on 7497, then daily at 18:00 London time. To look at pages, import `app.main` and run it on another port; its `__main__` block is what starts the orders.
- **Work in the copy under `Repos` in the user's home folder.** The OneDrive copy syncs with the laptop, so do not edit it or run Git there.
- **Before updating any older copy** of this repo, save its personal folders somewhere else or make sure they are in the private repo. Git removes them on the next pull, because they are no longer tracked.
- **Uncommitted files here are expected:** the paper book and price pulls change whenever the console runs. Leave them out of unrelated commits.
- **This repo is public.** No transcripts, personal figures, account numbers or keys in tracked files, tests and plans included.
- **Show plans as local files** in the side panel, not as GitHub links.
- **Run the full test suite in parallel groups.** It takes about 45 seconds in four, without `pytest-xdist`.

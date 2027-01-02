---
description: "Milestone v0.6 scoping: a remotely hosted, any-device version of the console, with a Python back end and a deliberate broker choice"
phase: 20-remote-architecture
type: Context
about: "Portfolio-Manager"
---

# Phase 20: Remote architecture

> **Updated 2027-01-02.** The user chose Render for the site and Supabase for its data and login, with the home PC publishing. That replaces the recommendation in section 3, the three-tier target in section 3b and the order of plans in section 7. The current plan is [20-01](20-01-PLAN.md), and the [roadmap](../../ROADMAP.md) has the order. Sections 1 to 7 are kept as the reasoning at the time, except for the update at the end of section 5.

Written 2026-12-18 from the user's request: run the engine "from any device, including sending and receiving orders, but most importantly the analysis and the decisions". It is also deliberate practice in remote hosting with a Python back end. This is a second version of the app, not a change to the local console, which keeps working as it does. See [the roadmap](../../ROADMAP.md), milestone v0.6.

Facts about vendors below are as known on 2026-12-18 and marked **(verify)** where a phase must check them against current docs before building on them.

## 1. Where things stand

| Piece | Today | What blocks "any device" |
|---|---|---|
| Console (`app/`, Dash) | Runs on the laptop at `127.0.0.1:8050`. A `Procfile` deploys `gunicorn app.main:server` to Render, without transcripts or IBKR | Local server; the Render copy has no state that survives a restart and no login |
| Data | Files in the repo and in gitignored folders (`data/raw`, `data/processed/commentary`, personal book) | A hosted app's disk is wiped on restart; personal data must never enter the public repo |
| Orders | `ibapi` socket to TWS or IB Gateway on the same machine | IBKR's API talks to a running, logged-in TWS or Gateway process. The IBKR phone and tablet apps expose no API |
| Scoring (17-05) | Claude Code skill on the user's subscription; `claude -p` headless | Needs a machine with Claude Code logged in |
| Theme playground | One static HTML file | Already works on any device; holds transcript text, so it is shared as a file, not a public link |

**Tablets.** An iPad cannot host this app: iPadOS runs no Python web server or Claude Code CLI worth relying on. A tablet works as a client, either opening the laptop's console over the network (Tailscale makes this private and simple) or a hosted copy. The refresh buttons (plan 17-10) work from a tablet in both cases, because the work runs on the host, not the tablet.

## 2. Language: keep Python

The analysis is pandas, numpy, Plotly and the `portutils` engine, about 300 tests' worth of Python. Rewriting it in JavaScript would cost months and buy nothing. JavaScript belongs only in an optional front end. "Vercel is for JavaScript" is mostly right:
- Vercel runs Python only as short serverless functions, with bundle-size and time limits that a pandas and Plotly app strains **(verify limits)**.
- It does not hold a long-running server process, which Dash is.

Vercel fits a JS front end calling a Python API hosted elsewhere, not the app itself.

## 3. Hosting options for a Python back end

| Option | Model | Fits | Costs and limits |
|---|---|---|---|
| **Google Cloud Run** | Your Docker container, scaled to zero when idle and started on a request: the "restarts and collapses" model | The console as-is (Dash in a container); scheduled jobs via Cloud Scheduler | Cold start of a few seconds; no persistent disk (state goes to a database or bucket); generous free tier **(verify)** |
| **Render** (already set up) | Long-running web service from the repo | Quickest path: the `Procfile` exists | Free tier sleeps when idle and wakes slowly; disk is ephemeral unless a paid disk is added **(verify)** |
| **Fly.io** | Containers on small VMs ("machines") that can stop when idle and start on demand; volumes for persistence | Console plus a small always-on broker box in one place | Small monthly cost for anything always on **(verify)** |
| **A small VM** (Hetzner, GCE e2-small, Lightsail) | An always-on Linux box you manage | IB Gateway, which must stay running and logged in | A few £/month; you patch it |
| Vercel + a Python API | JS front end on Vercel, FastAPI on one of the above | Practice with the industry-standard split | A second codebase; only worth it as a learning goal |

**Recommendation (superseded by §3b: the three-tier target).**
- **Analysis app:** Cloud Run, with the console in a container, behind a login, its state in a managed database. It is the most transferable skill (containers, IAM, managed services) and matches the scale-to-zero model the user described. Render stays as the quick fallback.
- **Broker:** separate, on whatever is always on (§5).

## 3b. Target architecture: the three-tier pattern (user, 2026-12-18)

The user asked whether the engine can take the shape of a remotely hosted client tool they have seen at work: an SQL database, Python in the middle doing the modelling, and a React front end. Yes. That pattern is ordinary three-tier web architecture, and it can be hosted at £0 to a few £ a month for one user. Python stays in the middle unchanged.

```
React front end (static files)         Vercel / Cloudflare Pages / GitHub Pages: free
        │  HTTPS + login token
        ▼
FastAPI service (Python)               Cloud Run (scale to zero) or Render
  imports portutils as it is today:    figures built by the SAME Plotly code, returned as
  Book, attribution, strategies,       fig.to_json(); React draws them with react-plotly.js
  imputation, scores ...
        │  SQL
        ▼
Postgres                               Neon or Supabase free tier
  ledger, syntheses, saved views,
  private book data (never git)
```

**Why nothing is rewritten:**
- The modelling stays in `portutils`.
- A thin FastAPI layer turns today's Dash callbacks into endpoints: "attribution for book X, range Y" returns the Plotly figure as JSON.
- React renders that figure with the same chart library Dash uses under the hood (Plotly.js), so the charts look and behave the same.
- Dash keeps running locally throughout. The two front ends share the API's logic, so the migration can go page by page.

**Free or low-cost tiers (checked 2026-12-18; re-check before relying on them):**
- **Cloud Run:** about 2 million requests a month free, plus a monthly free allowance of vCPU- and memory-seconds, pooled per billing account. It scales to zero, so cold starts take seconds.
- **Render free web service:** sleeps after 15 minutes without traffic. Waking takes about a minute, and local disk changes are lost on spin-down. Paid plans do not sleep.
- **Neon free plan:** $0. 1 GB of storage per project and 100 CU-hours of compute per project a month. Compute scales to zero after 5 minutes idle.
- **Vercel:** not JavaScript-only. It runs Python functions, FastAPI included, with a 500 MB bundle limit and up to 300 s per call on the free Hobby plan. That is enough for light endpoints. A pandas plus Plotly plus `portutils` service on Cloud Run is the safer home, with Vercel serving the React front end.

**What still costs money:**
- An always-on box for IB Gateway, if IBKR stays: a few £ a month (§5).
- The Claude API, if the hosted refresh buttons are used (§6): pay per use.

**What EY's version has that this needs in small form:**
- A login: Supabase Auth, Google sign-in on Cloud Run, or a simple token.
- Secrets in the host's secret store.
- Backups: Neon keeps point-in-time history.
- An audit trail: the ledger is already append-only.

## 4. State: the part hosting forces

A container's disk disappears on restart, so everything the app writes needs a home:
- the score ledger and syntheses;
- edits and saved views;
- order logs;
- cached prices.

| Data | Today | Hosted |
|---|---|---|
| Public, derived (scores, syntheses, price caches, outputs) | Git-tracked files | Keep in git, and have the app read them at build time. Writes from the app go to a database, synced back to git by a job, or the app commits through the GitHub API |
| Private (personal book, transcripts, account) | Gitignored local files | A managed Postgres (Neon or Supabase have free tiers **(verify)**) or a private bucket, never the repo |
| Secrets (broker keys, Claude API key if used) | `.env` via `portutils.utils.config` | The host's secret manager, read through the same `config` module |

Login is not optional once it is hosted, even for analysis only: the console shows a real account. Cloud Run's IAM or Google sign-in (Identity-Aware Proxy), or a simple auth layer in Flask, all work.

## 5. Orders: is IBKR still the right broker?

**What IBKR needs.**
- The TWS API (what `ibapi` uses) connects to a running TWS or IB Gateway that a person has logged into.
- Remotely that means an always-on VM running IB Gateway, with IBC (an open-source controller) to automate the daily restart.
- Re-authentication with two-factor on the IBKR Mobile app, about weekly **(verify)**.
- IBKR's newer Client Portal / Web API is REST, but for individuals it still runs through a gateway process with a browser login **(verify current OAuth access for individuals)**.
- So: workable, but never serverless, and some maintenance.

**What has been built on IBKR:**
- the read path (Phase 4);
- the order layer with acknowledgement and recovery (Phase 6);
- the live multi-currency rebalancer;
- listed options;
- the paper book.

That is substantial, but most of it is broker-neutral in shape (`Book`, `Fill`, `Order`). Only `ingestion/ibkr_requests.py` and the order app speak IBKR.

**Alternatives to evaluate in plan 20-03 (all verify):**

| Broker | API | Worth checking |
|---|---|---|
| Saxo (OpenAPI) | REST, OAuth, no local gateway | UK availability and ISA; instrument coverage; whether a retail account gets live API access |
| Trading 212 (public API) | REST, API key | The user already runs a pie there (10-08). Check order types and whether the API places orders on Invest and ISA accounts |
| Alpaca | REST, API-first, paper trading built in | Mostly US equities; availability to UK residents |
| IBKR, kept | TWS API via Gateway on a VM, or Web API | Keep the investment; accept the always-on box |

**Suggested path:**
- **First:** a broker interface in `portutils` (read positions, place, cancel, read fills), with the existing IBKR code as its first implementation. That is mostly a refactor along the seams that exist.
- **Then:** evaluate one REST broker against that interface on paper.
- **Decide** with both in hand, rather than now.

**Checked on 2027-01-02:**
- **Render cannot hold Gateway** on its free plan, because Gateway has to run all the time. It needs an always-on computer or a small server.
- **IBC was retired on 2026-09-01** and [its repo is archived](https://github.com/IbcAlpha/IBC). The [ib-gateway-docker](https://github.com/gnzsnz/ib-gateway-docker) image, which uses it, was still being updated in December 2026.
- **A login with two-factor approval is still needed about once a week**, and a server would have to store the IBKR password.
- **The Web API does not avoid this.** IBKR's [FAQ](https://www.interactivebrokers.ie/support/faq/content/make-requests-ibkr-without-running-56690654) says individual accounts must go through its own gateway program.
- **So Gateway stays on the home PC for now**, and the PC publishes what it reads. Plan 20-06 returns to this.

## 5a. Orders from the hosted site, with Gateway on the home PC

Chosen by the user on 2027-01-02: everything is hosted remotely except IB Gateway, which stays on a home PC that is always on. The two fit together. The dashboard does not need to run on the PC, because only a small program there has to talk to Gateway. Gateway keeps accepting connections from its own computer only.

```
phone or laptop -> site on Render -> order request in Supabase
                                            ^
                                            | the PC asks for new requests every few seconds
                                     order sender on the PC -> IB Gateway -> IBKR
```

1. The site shows the suggested orders that the PC published. The user ticks some, changes their size if wanted, and approves them with a fresh authenticator code. New orders cannot be entered.
2. The site saves an order request. It cannot send an order itself.
3. The order sender on the PC collects the request, checks it again and sends it through the existing order code.
4. The result goes back to Supabase, and the site shows it: sent, filled, or refused with the reason.

**Safety rules for plan 20-05:**
- Paper account first. A real account needs the same written approval in config as today.
- The PC makes the final checks: account, maximum order value, and current prices and positions. It never trusts the site's numbers.
- Each request has its own id and is sent once at most, even after a restart or a lost connection.
- A request expires after a few minutes, so an old one cannot go out when the PC comes back on.
- One sender only. The daily rebalance moves into it and waits for approval, so opening a dashboard no longer sends orders.
- The site shows when the PC and Gateway last checked in, and blocks approval when either is offline.

**What it depends on:** the PC being on and online, and a Gateway login with two-factor approval about once a week. The user will approve it on their phone; test this once away from home before 20-05 **(verify)**.

## 5b. Trader Workstation from the tablet

Trader Workstation, which the user mentioned, is a desktop app. On a tablet the user runs the IBKR app for manual trading. Orders from this engine on a tablet therefore come through the hosted app, sent by the always-on Gateway or a REST broker, not through TWS on the tablet.

## 6. Claude in the hosted version

- `claude -p` on a server needs a logged-in Claude Code, which ties a personal subscription to a server. That is not the right pattern for a hosted service.
- **Hosted:** refresh buttons call the Claude API (the pinned 17-05 API path), or queue a job for a Claude Code session to pick up.
- **Locally:** they keep using `claude -p` (17-10).

## 7. Proposed phases (milestone v0.6), revised for the three-tier target

1. **20-01 FastAPI service over `portutils`.** Endpoints for the analysis pages (portfolio paths, attribution, watch list, theme scores and syntheses) returning data and Plotly figure JSON. A Dockerfile, deployed to Cloud Run behind a login. Done when the API answers from the iPad.
2. **20-02 Postgres.** The ledger, syntheses, saved views and private book data in Neon (or Supabase), with an export back to git for the public derived files. Done when an approval made on the tablet survives a restart.
3. **20-03 React front end.** On Vercel or Cloudflare Pages: the Themes page first (it is the most interactive), then the portfolio views, all drawing the API's Plotly JSON. Dash stays as the local console meanwhile.
4. **20-04 Broker interface and broker choice.** Interface in `portutils`, IBKR as implementation one, one REST broker evaluated on paper. Decision recorded.
5. **20-05 Orders from any device.** IB Gateway with IBC on an always-on VM behind a private network, or the chosen REST broker. Every existing safety gate kept.
6. **20-06 Hosted refresh.** The 17-10 buttons in the hosted version call the Claude API (the pinned 17-05 path) or queue a job for a Claude Code session.

## Open questions for the user

- Budget for always-on hosting (a VM for IB Gateway is the one recurring cost)? Needed only for plan 20-06.
- ~~Is Cloud Run acceptable as the main host, or is staying on Render preferred?~~ Render (user, 2027-01-02).
- Which accounts must be reachable remotely: paper only at first, or live?

---
description: "Click-by-click setup that only the user can do for plan 20-01: the private site repo, the Render account, then the Supabase project"
phase: 20-remote-architecture
type: Guide
about: "Portfolio-Manager"
---

# Setting up the hosted console

These are the steps only you can do, because they create accounts in your name. Do them in order. Keep every password in your password manager. Never put one in a chat, or in a file that goes to GitHub.

| Part | What you get | Time |
|---|---|---|
| 1. Private repo | A private place for the site's code | 2 minutes |
| 2. Render | An account that can read that one repo | 5 to 10 minutes |
| 3. Supabase | The data store and the login | Follows in a later update to this guide |

## Part 1: The private repo

Render builds the site from a GitHub repo, so the repo comes first.

1. Open [github.com/new](https://github.com/new).
2. **Owner:** your own account. **Repository name:** `portfolio-site`.
3. Choose **Private**. This is the setting that matters most on this page.
4. Tick the option to add a **README**. It stops the repo being empty.
5. Press **Create repository**.

**Check:** the repo's page shows a **Private** label beside its name.

## Part 2: Render

[Render](https://render.com) is the company whose computers will run the site. Its free plan is enough to start with. The site goes to sleep after 15 minutes without a visit, and the next visit takes about a minute to wake it.

### Create the account

1. Open [dashboard.render.com/register](https://dashboard.render.com/register).
2. Choose **GitHub** and approve the sign-in. This saves you another password, and Render needs to reach GitHub anyway.
3. If it asks about a plan, stay on the free one. Render's guide says no payment is needed for free services. If it asks for a card, stop and tell me rather than entering one.

### Let Render see only the one repo

1. Open [github.com/apps/render/installations/new](https://github.com/apps/render/installations/new) and choose your own account if asked.
2. Under **Repository access**, choose the option for selected repositories only, and pick `portfolio-site`.
3. Save or install.

Leave your other repos out. Render does not need them: it downloads the dashboard's code from the public repo without signing in.

### Protect the account

1. Open [Render's account settings](https://dashboard.render.com/u/settings#account-security) and find **Account Security**.
2. Turn on **Two-factor authentication (2FA)** and scan the code with your authenticator app. Save any recovery codes in your password manager.
3. Check that [two-factor is on for GitHub](https://github.com/settings/security) too. You sign in to Render through GitHub, so anyone who gets into GitHub gets into Render.

### Stop here for now

**Do not press New, Web Service or Blueprint yet**, and do not connect the public `Portfolio-Manager` repo. The dashboard has no login of its own, so hosting it today would show it to anyone with the address. The site is created in Task 7, once the login is built and tested.

**Check:** you can open the [Render dashboard](https://dashboard.render.com), and it shows no services.

### What happens on Render later

This is for information only. In Task 7 you will press **New > Blueprint**, press **Connect** beside `portfolio-site`, check the list of what it will create, and press **Deploy Blueprint**. A Blueprint is a file in the repo, `render.yaml`, that describes the site, so there are no settings to fill in by hand except the secrets.

## When something looks different

Websites move their buttons. If a page does not match these steps, leave it as it is and say what you see. Do not include passwords, codes or recovery codes in a screenshot.

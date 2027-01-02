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
| 3. Supabase | The data store and the login | 15 minutes |
| 4. Go live | The site on Render, fed by this PC every hour | 20 minutes, once the checks pass |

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

## Part 3: Supabase

[Supabase](https://supabase.com) will hold the files this PC uploads, and check the login. It does not connect to GitHub or to Render. Each of them signs in to it with its own password.

### What goes where

| Detail | Secret? | Where you put it |
|---|---|---|
| Project URL | No | The `.env` file on this PC |
| Publishable key, starts `sb_publishable_` | No, it only identifies the project | The `.env` file on this PC |
| `publisher` password | **Yes** | Password manager, and the `.env` file on this PC |
| `site` password | **Yes** | Password manager. It goes into Render in Task 7 |
| Your own login password | **Yes** | Password manager only |
| Database password | **Yes** | Password manager only |
| Secret key, starts `sb_secret_`, or `service_role` | **Yes, the most of all** | Nowhere. Do not copy it: it ignores every permission rule, and this plan never uses it |

`.env` is a plain text file in the `Portfolio-Manager` folder on this PC. Git is set to ignore it, so it never goes to GitHub.

### Create the project

1. Open [supabase.com/dashboard](https://supabase.com/dashboard) and sign in as you do for the rental app.
2. Press **New project**. Use your existing organisation. The free plan allows two active projects, and this is the second.
3. **Name:** `portfolio`.
4. **Database password:** press the generate button and save it in your password manager.
5. **Region:** pick the exact region **West Europe (London)**, not the general "Europe" choice. It cannot be changed later.
6. If it offers options about the Data API or row-level security, leave the Data API on and turn on automatic row-level security if you see it. That means new tables start locked.
7. Create it, and wait a minute or two until it is ready.

### Close sign-up

1. Open [the sign-in settings](https://supabase.com/dashboard/project/_/auth/providers) and choose the `portfolio` project if asked.
2. Turn off **Allow new users to sign up**, and save.
3. Leave the **Email** provider on. It is how all three logins work.

### Make the three logins

Open [Authentication, then Users](https://supabase.com/dashboard/project/_/auth/users). Press **Add user**, and choose the option that creates a user with a password rather than sending an invitation. Tick the option to confirm the user automatically. Do this three times:

| Login | Email to use | What it is for |
|---|---|---|
| You | Your normal email | Opening the site |
| `publisher` | Your email with `+publisher` before the `@` | This PC, to upload |
| `site` | Your email with `+site` before the `@` | Render, to read |

Give each a different password of 30 or more letters and numbers from your password manager. Leave out symbols, because some of them confuse the `.env` file. The `+` addresses still reach your own inbox, so nobody else can claim them.

**Check:** the list shows three users.

### Put four details on this PC

1. Open the file with this command:

   ```powershell
   notepad "$env:USERPROFILE\Repos\Portfolio-Manager\.env"
   ```

2. Open [the project's API keys page](https://supabase.com/dashboard/project/_/settings/api-keys/) for the publishable key. The **Connect** button at the top of the project shows the project URL.
3. Fill in the four blanks straight after each `=`, with no spaces or quotation marks. Then save and close.

   ```
   SUPABASE_URL=
   SUPABASE_PUBLISHABLE_KEY=
   SUPABASE_PUBLISHER_EMAIL=
   SUPABASE_PUBLISHER_PASSWORD=
   ```

4. Say **"Supabase is ready"** in the chat. Do not paste any of the values.

### Protect your Supabase account

Open [Account, then Security](https://supabase.com/dashboard/account/security) and turn on **Multi-factor authentication**. Save the ten recovery codes in your password manager: they are shown once.

### What comes later

**The authenticator code for the site itself.** Supabase has no button for this. Our login page will show you a code to scan the first time you use it.

## Part 4: Go live

Do this after the `portfolio-site` pull request is merged. Nothing is uploaded to Supabase until step 3.

### 1. Look at what will be uploaded

```powershell
cd "$env:USERPROFILE\Repos\portfolio-site"; & "..\venv-portfolio\Scripts\python.exe" -m publisher.publish --list
```

This sends nothing. It names every file that would go. Check that you are happy with the list.

### 2. Know what it includes

The list covers your personal portfolio's holdings and trades, the paper account, prices, theme scores and the call transcripts. It leaves out the raw broker exports and the order logs. All of it goes to the private storage that only the publisher and the site can read.

### 3. Send it once

```powershell
cd "$env:USERPROFILE\Repos\portfolio-site"; & "..\venv-portfolio\Scripts\python.exe" -m publisher.publish --apply
```

It should end with "published".

### 4. Create the site on Render

1. Open the [Render dashboard](https://dashboard.render.com) and press **New**, then **Blueprint**.
2. Press **Connect** beside `portfolio-site`. If it is not listed, give Render access to it as in Part 2.
3. Render asks for five values:

   | Name | What to enter |
   |---|---|
   | `SUPABASE_URL` | The same as in the `.env` file |
   | `SUPABASE_PUBLISHABLE_KEY` | The same as in the `.env` file |
   | `SUPABASE_SITE_EMAIL` | The `+site` address |
   | `SUPABASE_SITE_PASSWORD` | The `+site` password, from your password manager |
   | `SITE_OWNER_EMAIL` | Your normal email, the one you will sign in with |

4. Check that the plan says **Free**, then press **Deploy Blueprint**. The first build takes several minutes.

### 5. Sign in straight away

Open the address Render shows, ending in `.onrender.com`. Sign in with your email and the password you made for yourself. The first time, it shows a code to scan with your authenticator app.

**Do this as soon as the site is up.** Until the authenticator is set up, your password alone would be enough to set up one.

### 6. Turn on the hourly task

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Repos\portfolio-site\publisher\install_task.ps1"
```

It runs at 25 minutes past each hour while you are signed in to Windows. To stop it, run the same line with `-Remove` at the end.

### 7. The real test

1. On the iPad, sign in and open Console, Themes and a call's transcript.
2. Try to save a view and to refresh the orders. Both should say "View only on the website".
3. Shut this PC down, wait 20 minutes and open the site again. The first page takes a minute or more to wake.

**Check:** the line at the bottom of each page says when the data was published.

## When something looks different

Websites move their buttons. If a page does not match these steps, leave it as it is and say what you see. Do not include passwords, codes or recovery codes in a screenshot.

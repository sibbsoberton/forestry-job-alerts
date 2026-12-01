# Setting up your job alerts (about 20 minutes, all free)

You need three free accounts. You never need to paste a password or key into a chat:
keys go straight into GitHub's "Secrets" page, where nobody can read them back.

## 1. GitHub (stores the app and runs it twice a day)
- Sign up at https://github.com if you don't have an account.
- The app goes in a private repository called `forestry-job-alerts`.

## 2. Resend (sends the emails)
1. Sign up at https://resend.com **using the email address you want alerts sent to**.
   (Without your own domain, Resend only lets you send to your own sign-up address. That's all we need.)
2. In Resend, open **API Keys** → **Create API Key**, name it `job alerts`, permission **Sending access**.
3. Copy the key (starts with `re_`). Keep the tab open for step 3.

## 3. Put the key in GitHub
In your repository on GitHub: **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Add two:
- Name `RESEND_API_KEY`, value: the key you copied.
- Name `ALERT_EMAIL_TO`, value: your email address (the same one you signed up to Resend with).

## 4. Render (hosts the web page)
1. Go to https://render.com and **sign in with GitHub**.
2. Click **New +** → **Blueprint**, choose `forestry-job-alerts`, then **Apply**.
   Render reads `render.yaml` and creates a free static site.
3. When it finishes, copy the site address (like `https://forestry-job-alerts.onrender.com`).
4. Back in GitHub: **Settings** → **Secrets and variables** → **Actions** → **Variables** tab → **New repository variable**:
   name `SITE_URL`, value: that address. (This puts a link to the site in each email.)

## 5. Start it
In GitHub, open the **Actions** tab. If asked, click **I understand my workflows, go ahead and enable them**.
Click **Update jobs** → **Run workflow**. After a minute or two:
- the site shows the current matching roles, and
- you get a first email listing every strong match open right now.

From then on it runs by itself at 7 AM and 5 PM (Toronto time) and only emails you about roles it hasn't sent before.
If a run fails, GitHub emails you and the site's footer shows which job board had trouble.

## Optional: more listings from Adzuna (5 minutes)
Adzuna is a free job-search service that collects roles from many boards (including some that
forbid automated reading themselves, like Indeed).
1. Sign up at https://developer.adzuna.com/signup and open your dashboard to see your **Application ID** and **Application Key**.
2. In GitHub: **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Add
   `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`.
The next run picks them up automatically. Without them, the site footer shows Adzuna as "off".
The app makes only 2 Adzuna requests per run (4 a day). The searches are listed under `adzuna_searches` in `config.yaml`; each extra line adds 2 requests a day.

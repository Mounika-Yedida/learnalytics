# Setup guide

## A. Run on your computer (Windows)
You need Python 3.10+ and a PostgreSQL database (your current one works).

1. Unzip, and open a terminal in the inner `learnalytics` folder (the one with `run.py`).
2. Copy your old `.env` file into this folder. No `.env` yet? Run `copy .env.example .env` and fill it in.
3. Run:

        python -m venv .venv
        .venv\Scripts\activate
        pip install -r requirements.txt
        python -m backend.init_db
        python run.py

4. Open http://127.0.0.1:5000

`init_db` adds the new profile and sign-in columns. Your existing rows are kept. Back up an important database first.
Node.js is only needed if you edit the React files: `npm install`, then `npm run build`.

## B. AI questions
Keep `GEMINI_API_KEY` in `.env`. Sign in as an instructor, open a course, then **Questions > Generate**.
If it fails, the message says why (rejected key, quota, model name), and the terminal shows Google's full reply.
New questions are drafts: check each answer before approving it.

## C. Google login
1. Go to https://console.cloud.google.com and create a project.
2. Open **Google Auth Platform**, fill in the app name and support email, and choose **External**.
3. **Clients > Create client > Web application**.
4. Add these **Authorised redirect URIs**:
   - `http://127.0.0.1:5000/api/auth/google/callback`
   - `https://YOUR-APP.onrender.com/api/auth/google/callback`
5. Put the client ID and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
6. Under **Audience**, publish the app. In testing mode only the test users you add can sign in.

Open the app as `127.0.0.1`, not `localhost`. The Google button appears only when both values are set.
An existing email keeps its role. A new email becomes a student. Staff accounts are still created by the admin.

## D. Password reset email
On your computer with nothing configured, the reset link is printed in the terminal.
For the live site, create a free account at https://www.brevo.com, verify a sender email, create an API key,
and set `BREVO_API_KEY` and `MAIL_FROM`. Render's free plan blocks normal SMTP (Gmail), so use this.
If sending fails with an "unrecognised IP" message in the log, adjust Brevo's authorised IP setting.

## E. Put it online (Render + Neon)
**Before you start:** the demo accounts (including the admin) use the password `Demo@1234`, which is written in
the README. On a public site anyone could sign in with it.
- New database: set `SEED_PASSWORD` to a strong password before the first deploy.
- Existing database: sign in as admin, open **Users**, and set a new password for every demo account.

Steps:
1. Push the project to GitHub. Check that `.env` is not uploaded.
2. Create a database at https://neon.tech and copy the connection string (skip if you have one).
3. In https://render.com choose **New > Blueprint**, pick the repository, and set **Blueprint Path** to
   `learnalytics/render.yaml`.
4. Enter `DATABASE_URL`, `GEMINI_API_KEY`, `APP_URL` (your `https://...onrender.com` address) and the Google
   and Brevo values. Leave `GOOGLE_SITE_VERIFICATION` empty for now.
5. If Render gives a different address from the one you expected, correct `APP_URL` and the Google redirect URI.

Already have a Render service? Keep it: push the code and add the new variables under **Environment**.

## F. Get it on Google
1. Open https://search.google.com/search-console and add a **URL prefix** property with your full address.
2. Choose **HTML tag** verification. Copy only the text inside `content="..."`.
3. Set it as `GOOGLE_SITE_VERIFICATION` in Render, wait for the redeploy, then click **Verify**.
4. Under **Sitemaps**, submit `sitemap.xml`.
5. Paste your home page address into **URL inspection** and click **Request indexing**.

Indexing can take days or weeks and is not guaranteed. Only the public home page is meant to be indexed;
dashboards stay behind login. A link to your site from your GitHub page or profile helps Google find it.
Free Render services sleep when idle, so the first visit can be slow.

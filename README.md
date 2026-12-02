# Quillwork

Personal, local LinkedIn post automation. Gemini writes a draft before each scheduled slot, you get a Mac notification, you approve, edit, regenerate or skip it at http://localhost:8787, and it publishes to your LinkedIn at the slot time.

## Setup (one time)

1. **Gemini key:** create one at https://aistudio.google.com/apikey
2. **LinkedIn app:** go to https://www.linkedin.com/developers/apps and click **Create app**.
   - LinkedIn requires the app to be linked to a Company Page. Any page you admin works; you can create a blank one.
   - **Products** tab: add **Sign In with LinkedIn using OpenID Connect** and **Share on LinkedIn**.
   - **Auth** tab: add the redirect URL `http://localhost:8787/callback`, then copy the Client ID and Client Secret.
3. Install and configure:
   ```sh
   cd ~/Developer/Projects/quillwork
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   cp .env.example .env   # fill in the three values
   ```

## Run

```sh
.venv/bin/python app.py
```

Open http://localhost:8787, click **Connect LinkedIn**, then go to **Settings** and fill in your profile (about, voice, audience, formatting, topics) and schedule.

## Run in Docker (keeps running)

```sh
mkdir -p data && cp posts.db settings.json token.json data/ 2>/dev/null  # once, to keep existing posts and login
docker compose up -d --build
```

- Open http://localhost:8787. Data lives in `./data` (posts, settings, token, images, backups).
- `restart: unless-stopped` brings it back after a crash or a Docker Desktop restart. Turn on Docker Desktop's "Start Docker Desktop when you sign in" so it survives a reboot.
- Set `TZ` (default `Asia/Kolkata`) so the schedule is local time: `TZ=Europe/London docker compose up -d`.
- Mac notifications don't work from inside the container; set up the Slack bot to get drafts and alerts there.
- Logs: `docker compose logs -f`. Stop: `docker compose down`. After pulling new code: `docker compose up -d --build`.
- The Mac must be awake at post time; a sleeping Mac pauses Docker too.

## Sign-in and public URL

Quillwork has its own sign-in. With no password set it is open, which is fine on `localhost` only.

1. `python app.py hash-password` (in Docker: `docker compose run --rm quillwork python app.py hash-password`) and put the printed `QUILLWORK_PASSWORD_HASH=...` line in `.env`.
2. Optional 2FA: `python app.py new-totp`, add the key to your authenticator app, then put `QUILLWORK_TOTP_SECRET=...` in `.env`. Sign-in then asks for the 6-digit code.
3. Restart. Sessions last 30 days; **Sign out** is in the top bar. Changing the password signs out every session. Five wrong tries from one address lock it out for 15 minutes.

**Sign in with Google** (instead of, or as well as, the password):
1. In [Google Cloud Console](https://console.cloud.google.com/apis/credentials): create a project, set up the OAuth consent screen (External; add yourself as a test user), then **Create credentials → OAuth client ID → Web application**.
2. Under **Authorized redirect URIs** add `http://localhost:8787/auth/google/callback`, plus `<PUBLIC_URL>/auth/google/callback` if you use one.
3. Put `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `QUILLWORK_ALLOWED_EMAILS` (comma-separated) in `.env` and restart. Only those verified Google accounts get in; your Google account's own 2FA applies. Without the email list Quillwork refuses to start. Remove `QUILLWORK_PASSWORD_HASH` to make Google the only way in.

To serve it at a real URL, put it behind an HTTPS proxy (for example Caddy: `reverse_proxy quillwork:8787` plus `header X-Frame-Options DENY`), set `PUBLIC_URL=https://quill.example.com` in `.env`, and add `https://quill.example.com/callback` to your LinkedIn app's redirect URLs. With `PUBLIC_URL` set and no password, Quillwork refuses to start.

## How it works

- Every minute it checks for upcoming slots. Each slot within `draft_hours_ahead` hours gets a draft (status: draft).
- **Approve** posts it at the slot time. **Post now** posts immediately. **Regenerate** rewrites the draft, using your feedback if you give any. **Skip** leaves that slot empty.
- A draft that is not approved before its slot becomes `missed` and is never posted on its own.
- The "Write draft" box turns your own idea into a draft for the next free slot.
- **Links:** put a URL in an idea and Quillwork reads the page and drafts from it, with the link before the hashtags. If the page can't be read (login walls, JavaScript-only sites like X) it writes from your note alone.
- **Suggest ideas** asks Gemini for 5 post ideas from your profile and topics, avoiding your recent posts and queued ideas. Each has **Write draft** and **Save** buttons. It takes 10 to 20 seconds.
- **Save for later** queues ideas (one per line). Each scheduled draft uses the oldest queued idea; with none queued it picks the topic you posted about least recently.
- **Images:** "Add image" on a draft has Gemini (`gemini-3.1-flash-image`, change with `image_model` in settings.json) draw a square illustration; it is uploaded with the post. Files live in `images/`.
- **Calendar** shows this week and the next four: published, approved, draft and open slots.
- **Engage reminder:** a Mac notification an hour after a post goes live, to reply to comments.
- **Slack (optional):** every new draft arrives as a DM with **Approve**, **Regenerate**, **Rewrite with feedback** (opens a form) and **Skip**; the result is posted in the draft's thread. Publish results and the engage reminder come there too. Edit text and Post now stay on the web page. Slack must reach Quillwork, so it needs a `PUBLIC_URL` (see below). Setup: at https://api.slack.com/apps choose **Create New App → From a manifest**, paste `slack-app-manifest.yml` with your URL, install it to your workspace, then put the **Bot User OAuth Token** (`SLACK_BOT_TOKEN`), the **Signing Secret** (`SLACK_SIGNING_SECRET`) and your own member ID (`SLACK_USER_ID`: your Slack profile → ⋮ → Copy member ID) in `.env` and restart. Requests without Slack's signature, older than 5 minutes, or from anyone else are ignored.
- **Backups:** once a day `posts.db` and `settings.json` are copied to `backups/` (newest 14 kept).
- **Started late?** Quillwork only runs while `app.py` does. On start it writes any draft due in the next 24h and posts approved posts up to 6 hours late; older ones come back as failed so you can Post now or Skip.
- **X (Twitter):** "Make X version" condenses a post to 280 characters or fewer. "Share on X" opens X's composer with it prefilled, and you click Post. This needs no X API or developer account.
- Data lives in this folder: `settings.json`, `posts.db` (SQLite) and `token.json` (your LinkedIn token, chmod 600, not encrypted).

## Limits

- It only runs while the app is running and your Mac is awake. An approved post whose slot passed while the Mac was asleep goes out as soon as the app runs again.
- The LinkedIn token lasts about 60 days. The home page warns you, and you click reconnect.
- Text posts only (no images yet). No engagement analytics, because LinkedIn's API doesn't provide them for personal profiles.

Tests: `.venv/bin/python test_app.py`

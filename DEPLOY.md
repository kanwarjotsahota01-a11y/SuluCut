# Putting SuluCut on a server

SuluCut runs as three containers on one Linux server: the app, PostgreSQL, and Caddy (which handles HTTPS).

## What you need

- A Linux server with Docker. Clipping is CPU work: plan on **8+ CPU cores, 16 GB RAM and 200+ GB of disk** if
  several people will use it. Transcription runs at roughly 10x real time per video on 4 cores.
- A domain name pointing at the server (an `A` record).
- An AI key (see "Choose your AI" in the README). Optional: a Google "Web application" OAuth client, and an SMTP
  service for emails.

## Steps

1. Copy this folder to the server (or `git clone` it there).
2. `cp .env.example .env` and fill it in: the AI lines, `SULUCUT_DOMAIN`, `POSTGRES_PASSWORD`, and
   `COMPOSE_PROFILES=own-https` if the server is SuluCut's alone. Put key files, if you use files, in `./secrets/`.
3. `docker compose up -d --build`
   The first start downloads the speech model (about 480 MB) and creates the database tables.
4. Open `https://your-domain` and sign up. With Docker, accounts are on (`SULUCUT_ACCOUNTS=1`), so everyone signs in.
   Every new account is a normal user.
5. Make yourself an admin, on the server: `docker compose exec app python -m studio.admin grant you@example.com`
   The admin dashboard is then at `https://your-domain/admin`. It answers "not found" for everyone who is not an
   admin, and no page or web request can make someone an admin: only that command can.
6. Sign in as that admin, open **Settings, AI**, and add your AI key there (or put it in `.env`).

## A private studio for two people (owner + one member) on a VPS

SuluCut V2 can be a private studio for exactly two people. In `.env`:

```
SULUCUT_ACCOUNTS=1
SULUCUT_PRIVATE=1          # nobody can sign up
SULUCUT_MAX_MEMBERS=1      # the owner and one invited member
SULUCUT_OWNER_EMAIL=you@example.com          # set on the server only, never committed
SULUCUT_OWNER_PASSWORD=a-long-password-here
SULUCUT_EXPORT_SLOTS=1
```

`docker compose up -d --build`, sign in with the owner's email and password, open `/admin`, **Users, Invite**, and
send the password it shows (once) to your member yourself. Disabling their account in the same place signs them
out everywhere at once and frees the place. Every video, clip, export and caption file is only reachable by the
account that made it: the server checks the session on every request and never trusts an id sent by the browser.

**Sizing for a 6 vCPU / 12 GB VPS.** Measured with `tools/benchmark.py` (see `docs/BENCHMARKS.md`): drawing one
30-second clip is CPU work that scales with cores, and several clips at once share the processors rather than
finishing sooner; memory stayed near 1.5 GB with six 30-second clips drawn together. Six clips at once therefore
queue safely rather than crash the server. Run `python tools/benchmark.py` on the VPS itself and keep
`SULUCUT_RENDER_PIECES` and `SULUCUT_EXPORT_SLOTS` where the "seconds per clip" stops improving. Your own computer
does not need to stay on: everything runs on the server.

**Backups.** Everything is in the Docker volumes: the data folder (videos, clips, exports, captions, `ai.json`) and
PostgreSQL. Back up with `docker compose exec db pg_dump -U sulucut sulucut > sulucut.sql` and a copy of the data
volume; restore by loading the dump into a fresh database and putting the data folder back before starting the app.

## Connecting YouTube, Instagram and TikTok

People connect their accounts with one click in **Settings, Connected apps**: they press Connect, sign in on the
platform's own page, and come back. For that, the server needs one app registered with each platform. An admin can
do it right there: press **Set up** on a platform, follow the steps shown, and paste the app's id and secret (or put
them in `.env`, see `.env.example`). The redirect address to register is shown in the panel, with a Copy button.

- **YouTube** (Google Cloud): an OAuth client of type Web application, with YouTube Data API v3 turned on. Until
  Google verifies the app, people see a warning screen and uploads stay private.
- **Instagram** (Meta for Developers): a Business app with Instagram (API setup with Instagram login). Works with
  Creator and Business accounts. Until Meta reviews the app, only accounts added as testers can connect. Instagram
  fetches each clip from a one-hour signed link on your site, so the site needs a public https address.
- **TikTok** (TikTok for Developers): an app with Login Kit and the Content Posting API (Direct Post), scopes
  `user.info.basic` and `video.publish`. Until TikTok audits the app, clips are posted as private (SuluCut does
  this by itself and says so on the account).

Instagram and TikTok only accept https redirect addresses.

## Google setup (sign-in and YouTube)

In Google Cloud, create an OAuth client of type **Web application** with these redirect URIs:

- `https://your-domain/auth/google/callback`
- `https://your-domain/oauth/youtube/callback`

Enable **YouTube Data API v3** in the same project. Posting publicly to YouTube needs Google's API audit;
until then uploads from the API stay private.

## Email

Set the `SULUCUT_SMTP_*` lines and `SULUCUT_MAIL_FROM` to send password-reset and confirmation emails through any
SMTP service. On a public site also set `SULUCUT_VERIFY_EMAIL=1`, so people confirm their address before clipping.
Without SMTP on an HTTPS site, no reset emails can be sent.

## Good to know

- **Data**: everything lives in two Docker volumes, `pgdata` (accounts, AI usage) and `data` (videos, clips).
  Back both up. `docker compose exec db pg_dump -U sulucut sulucut > backup.sql` dumps the database.
- **Capacity**: `SULUCUT_JOB_WORKERS` is how many videos are processed at once; `SULUCUT_MAX_LIVE` is how many live
  streams are recorded at once. Raise them only as far as the CPU allows.
- **One server only**: jobs and live recordings run inside the app process. Do not start a second copy of the app
  against the same data.
- **YouTube downloads from data centres** are sometimes refused by YouTube ("confirm you're not a bot"). If links
  fail on the server but work at home, the server's address is the cause. SuluCut then pauses YouTube links for a
  few minutes and says so; uploads and Twitch or Kick links keep working.
- **Updates**: `git pull && docker compose up -d --build`. A restart pauses videos in progress (they pick up
  where they stopped) and live recordings (clips already found are finished from the saved stream).
- **Open sign-up**: anyone who can reach the site can make an account and use your AI key. On a public address,
  keep the limits in `.env` sensible, or put the site behind your own access control.

## A server that already runs other sites

Leave `COMPOSE_PROFILES=own-https` out of `.env`. SuluCut then listens only on `127.0.0.1:8765` and the web
server that is already there forwards the domain to it: see `deploy/nginx-sulucut.conf`, or
`deploy/docker-compose.traefik.yml` for Traefik.

## Cloudflare CDN in front

With the record proxied (orange cloud):

- Set `SULUCUT_CLIENT_IP_HEADER=CF-Connecting-IP` in `.env`, so rate limits see each visitor, not Cloudflare. The
  header is only believed for connections that really come from Cloudflare's address ranges.
- Images, videos and scripts under `/brand/` and `/assets/` are cached by Cloudflare automatically. Signed-in
  pages, clips and the API send `private` or `no-store` and are never cached by Cloudflare.
- Use SSL/TLS mode Full (strict) with a Cloudflare origin certificate in `secrets/` and
  `SULUCUT_CADDYFILE=Caddyfile.origin`.
- Cloudflare's standard plans refuse requests over 100 MB. SuluCut sends big uploads in pieces
  (`SULUCUT_UPLOAD_PART_MB`, 40 by default), so large files still work.

## Speech to text on a graphics card

Optional. A second machine with an NVIDIA card can do most of the transcription much faster:
`deploy/gpu/docker-compose.yml` runs it, and `SULUCUT_ASR_URL` plus `SULUCUT_ASR_TOKEN` on the main server point
at it. Keep its port closed to the internet. If it is unreachable, the main server carries on with its own
processor.

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="web/brand/logo-silver.svg">
  <img src="web/brand/logo.svg" alt="SuluCut" width="320">
</picture>

### Long videos and live streams in. Captioned vertical clips out.

Free and open source. It runs on your own computer, with your own AI key.

[![Check](https://github.com/kanwarjotsahota01-a11y/SuluCut/actions/workflows/check.yml/badge.svg)](https://github.com/kanwarjotsahota01-a11y/SuluCut/actions/workflows/check.yml)
![Python 3.10 to 3.13](https://img.shields.io/badge/python-3.10%20to%203.13-7B35FF)
[![MIT licence](https://img.shields.io/badge/licence-MIT-38BDF8)](LICENSE)

<img src="docs/home.jpg" alt="The SuluCut home page: paste a link and press Make clips" width="840">

</div>

Paste a YouTube, Twitch or Kick link (or upload a file) and SuluCut finds the moments worth clipping, cuts them to
9:16, adds word-by-word captions and a hook, and can post them to your connected accounts. It can also record a
live stream and clip the highlights while the stream is still running.

| Edit every clip | Design your own caption styles |
|---|---|
| ![A finished clip with its title, caption and hashtags](docs/clip.jpg) | ![The style editor](docs/styles.jpg) |

## Instagram AI Captions — review candidate

Upload your own recording directly, choose a multilingual local speech model, review word-level captions and
render the complete recording (no automatic trimming). See [Instagram setup and verification](docs/INSTAGRAM-CAPTIONS.md).
This is an independent feature in the existing Windows/browser studio, not a new app.

## New in V2.0 PRO MAX ULTIMATE

<img src="docs/images/readme-header.png" alt="SuluCut V2: Create. Clip. Edit. Publish." width="840">

- **20 Pro caption styles** that really move in the finished clip: bounce, karaoke sweep, typewriter, fade, slide,
  neon glow, rainbow and impact, on top of Pop, Box and Fill.
- **Captions in their own letters**: Punjabi in Gurmukhi (new), Hindi in Devanagari, Urdu right to left.
- **Fix captions word by word**: change a word or its timing, split or join words, undo and redo, then re-make.
  Download the captions as **SRT, WebVTT (each word timed) or JSON**.
- **Virality Potential**: a 0-100 score with the nine measured parts behind it. An estimate, not a promise of views.
- **Export your way**: MP4 (H.264 or H.265) or WebM, 720p to 4K, 24/30/60 fps, your own bitrate, checked with
  ffprobe before you download it. No watermark.
- **A private studio for two**: `SULUCUT_MAX_MEMBERS=1` and invite your one member from the admin page.
- **Silver look**, with the classic violet one click away in Settings, Appearance.

| The 20 Pro caption styles (real rendered frames) | Gurmukhi · Devanagari · Urdu |
|---|---|
| ![20 Pro caption styles](docs/images/pro-captions.png) | ![Punjabi](docs/images/captions-pa.png) ![Hindi](docs/images/captions-hi.png) ![Urdu](docs/images/captions-ur.png) |

What was tested and how, and what is not done yet: [docs/V2-STATUS.md](docs/V2-STATUS.md). Measured speed and memory:
[docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## Download

**[Get the latest release →](https://github.com/kanwarjotsahota01-a11y/SuluCut/releases/latest)**

| Your device | Get this | Then |
|---|---|---|
| **Windows 10 / 11** | `SuluCut-Setup-<version>.exe` | Run it. It installs Python, ffmpeg and SuluCut by itself, then puts a SuluCut icon on your desktop and in the Start menu. No administrator rights needed. |
| **Windows, no installer** | `SuluCut-<version>.zip` | Extract to `C:\SuluCut`, double-click `INSTALL-WINDOWS.bat`, then `START-SULUCUT.bat`. |
| **Mac** | `SuluCut-<version>.zip` | Extract, then double-click `START-SULUCUT.command`. The first time, right-click it and choose **Open**. |
| **Linux** | `SuluCut-<version>.zip` | Extract, run `./install.sh`, then `./start-sulucut.sh`. |
| **Phone or tablet** | nothing to install | On your computer start **SuluCut on my Wi-Fi** (`START-SULUCUT-WIFI.bat`, or `./start-sulucut-wifi.sh`) and open the address it shows in your phone's browser. Anyone on that Wi-Fi can use it, so use it at home. |
| **Server** | this repository | `docker compose up -d` (see [DEPLOY.md](DEPLOY.md)). Switch sign-in on with `SULUCUT_ACCOUNTS=1`. |

Do not bypass Windows security warnings. Use a trusted, publisher-signed installer for real installations. The first start downloads the speech model once (about 480 MB). Then open the **AI** page, choose your AI
service, paste your key and press **Save**.

Keep SuluCut in a short folder that stays put (`C:\SuluCut`, `~/sulucut`): long folder paths stop the speech model
from loading on Windows.

**Windows installer updates require approval and trusted signatures.** Installed Windows copies check signed release metadata and verify the installer before opening its wizard. Unsigned releases cannot be installed through the updater. Other copies retain their existing update settings.

**Updates on other devices.** SuluCut looks for a new version every minute. When there is one, SuluCut
installs it by itself while nothing is recording or being made (**Update automatically**, on by default; switch
it off in Settings → Updates), or press **Update now**. This works for the `.exe`, the ZIP and a
git copy alike: the new files come straight from GitHub, and your videos, clips, keys and settings stay as they are. If a
new version doesn't start, the one you had is put back.

### From the code, with git

```bash
git clone https://github.com/kanwarjotsahota01-a11y/SuluCut.git ~/sulucut      # on Windows: C:\SuluCut
cd ~/sulucut
./install.sh                     # on Windows: INSTALL-WINDOWS.bat
./start-sulucut.sh               # on Windows: START-SULUCUT.bat
```

It opens at http://127.0.0.1:8765, with no sign-in.

### Making a new release

Push a tag (`git tag v1.0.1 && git push origin v1.0.1`), or run **Actions → Release → Run workflow**. GitHub builds
the ZIP and the Windows installer (`packaging/build.sh`), checks they install and start on Windows, a Mac and Linux,
and publishes them on the Releases page. To build them on your own computer: `bash packaging/build.sh 1.0.1` (needs
`makensis`).

## What it does

- **Clips from any video.** Transcribes the audio, asks an AI which moments would hold a stranger's attention, and
  renders each one with captions in one of three styles.
- **Live clipping.** Records a stream into a rolling buffer and clips as it happens, using loudness, chat activity
  and the transcript.
- **Workspaces per creator.** Channels, clip settings, posting rules and an activity log for each creator you clip.
- **Posting.** Connect YouTube, Instagram, TikTok, X, LinkedIn and Threads with your own developer apps, then queue or auto-post finished clips, with spacing and daily caps (see
  [Posting your clips](#posting-your-clips)).
- **No sign-in on your own computer.** It opens straight into the dashboard. On a shared server, switch accounts on
  (`SULUCUT_ACCOUNTS=1`) for email or Google sign-in and an admin dashboard.
- **Your own AI.** Gemini, OpenAI, Grok, Groq, OpenRouter, Claude, a local model through Ollama, or anything that
  speaks the OpenAI chat format. A working AI key is needed: without one, no clips are made.

### Buffered quality review (optional)

Off by default. Turn it on for a streamer under their settings, **How the AI decides**. Instead of reacting to
jumps and phrases, SuluCut waits for a batch of 10 to 15 minutes, looks at frames and the transcript together, and
makes at most one clip, only when two checks approve it. Many batches give no clip. It uses your own score,
length and clips-per-hour settings. It needs an AI model that can look at pictures, and sends frames of the stream
to your AI service, which usually costs more per check than words alone. The AI sees still frames, not video, so it
can miss quick or quiet moments. A moment already clipped by hand is not clipped again.

## Choose your AI

SuluCut needs a chat model that can return JSON. The easy way is in the dashboard: the **AI** page. Pick the
service, paste your key, press **Find models** to choose from the service's own list, then **Save and test**. The
key is kept in the data folder on your machine and is never shown again.

If you prefer a file (or run a server), the same three things can go in `.env`. What is saved in the dashboard wins:

```ini
SULUCUT_AI_PROVIDER=gemini
SULUCUT_AI_MODELS=gemini-2.5-flash
SULUCUT_AI_KEY=your-key-here
```

| `SULUCUT_AI_PROVIDER` | Service | Where to get a key |
|---|---|---|
| `gemini` | Google Gemini | https://aistudio.google.com/apikey |
| `openai` | OpenAI | https://platform.openai.com/api-keys |
| `xai` | Grok (xAI) | https://console.x.ai |
| `groq` | Groq | https://console.groq.com/keys |
| `openrouter` | OpenRouter (many models, one key) | https://openrouter.ai/keys |
| `anthropic` | Claude | https://console.anthropic.com |
| `deepseek` | DeepSeek | https://platform.deepseek.com/api_keys |
| `mistral` | Mistral | https://console.mistral.ai/api-keys |
| `together`, `fireworks`, `cerebras`, `nvidia` | Hosted open models | each service's own site |
| `moonshot`, `qwen` | Kimi, Qwen | each service's own site |
| `lmstudio` | A model on your own machine, no key | https://lmstudio.ai |
| `ollama` | A model on your own machine, no key | https://ollama.com |
| `custom` | Any OpenAI-compatible address: also set `SULUCUT_AI_BASE_URL` | |

- `SULUCUT_AI_MODELS` is the model id exactly as the service names it. Model names change often, so check the
  service's current list. Several ids separated by commas are tried in order, which gives you a fallback.
- A fast, inexpensive model is the right choice. A one-hour video is read in about four requests.
- You pay the AI service directly for what you use. The **AI usage** page in the app shows how many requests and
  tokens each video took.
- Speech to text does not use the AI service. It runs on your own machine, so audio never leaves it.

### Use your SuluCut from anywhere (Windows)

Double-click **`ONLINE-SULUCUT.bat`** and type **1**. The first time, choose the email and password you sign in with.
You get a web link that opens your full SuluCut on any phone or computer, for as long as that window is open and this
PC is on. Close the window (or press Ctrl+C) and SuluCut is private again.

- It uses Cloudflare's free tunnel (downloaded once, about 50 MB). The link is new each time you go online.
- While it is open, everyone signs in. Nobody can make an account on their own: add friends with **2** in the same
  window, and send them the password it shows. They see only their own videos, but use this PC and your AI key.
- Use a strong password: anyone with the link and your password gets into your SuluCut.

### Your own SuluCut on Google Cloud (always on, no PC needed)

Open [Google Cloud Shell](https://shell.cloud.google.com) (signed in with your Google account), paste this line and
press Enter:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/kanwarjotsahota01-a11y/SuluCut/main/deploy/google-cloud.sh)
```

On a phone, where pasting into Google's terminal often doesn't work: tap
[**Open in Cloud Shell**](https://shell.cloud.google.com/cloudshell/open?cloudshell_git_repo=https://github.com/kanwarjotsahota01-a11y/SuluCut&cloudshell_git_branch=main&cloudshell_workspace=deploy&show=terminal),
press **Confirm** (or **Trust**), then type `bash go` and press Enter.

It makes a server of your own in your Google Cloud project, with a fixed `https://…sslip.io` link that works all the
time, on any device. Before anything costs money it shows the price and waits for your **yes**: about $58 a month for
the standard size (2 processors, 8 GB) or $34 for the small one (2 shared processors, 4 GB), billed by Google. New
Google Cloud accounts get a free trial ($300 to use in 90 days), so the first 90 days cost nothing.

- It's private: you choose your email and password at the end, and only friends you add can sign in.
- It updates itself from GitHub every 30 minutes. Live recordings carry on through updates.
- Paste the same line again any time to add friends, update now, pause the server (most of the cost stops), or
  delete it all.
- YouTube refuses data-center servers more often than home PCs. If it does, add your YouTube sign-in in
  **Settings, Updates** (cookies.txt).

### SuluCut on Railway

1. On [railway.com/new](https://railway.com/new) choose **Deploy from GitHub repo** and pick your SuluCut. It builds
   from the Dockerfile by itself (`railway.json`).
2. Open the service, **Variables**, and add `SULUCUT_OWNER_EMAIL` and `SULUCUT_OWNER_PASSWORD` (at least 10
   characters). That is how you sign in; nobody else can make an account.
3. **Settings, Networking, Generate Domain** gives you the link.
4. To keep videos across updates, add a **Volume** to the service with mount path `/data`.

Railway rebuilds it by itself each time GitHub gets a new version. It costs Railway's usage prices: SuluCut needs
about 2 GB of memory, and the free trial (1 GB, 0.5 GB of storage) is too small for the speech model and videos.

### When YouTube refuses a video or a live stream

YouTube changes often, and needs a small helper program (Deno) on the computer. SuluCut brings it along with its other
parts, nothing to install by hand. If a link or a live stream is still refused:

1. Press **Try again** on the video.
2. If it keeps happening, press **Fix YouTube** (on the video, or in **Settings → Updates**). SuluCut gets the newest
   helper and starts itself again.
3. Still refused? The video shows what YouTube said. In **Settings → Updates**, add **your YouTube sign-in**: a
   cookies.txt file of youtube.com, exported with a browser extension while signed in. Use a spare YouTube account, not
   your main channel. SuluCut only uses it when every other way is refused.
4. Private, members-only and age-limited videos can't be fetched. Upload the video file instead.

### Auto full screen

New clips follow the picture: a camera beside a reaction video becomes one above the other, one person fills the screen,
black edges are cut off. To have one fixed layout, pick a style with another **Layout** in **Styles**.

### Videos in other languages

**Spoken language** (under Options when adding a video, and on a streamer's Setup page) is on **Auto**: SuluCut
listens to a few places in the video, finds out which language is spoken, and uses the right speech model. Or pick one
of 64 languages yourself, such as English, Punjabi, Hindi, Urdu, Arabic, Spanish, French, Portuguese, German, Bengali,
Tamil or Turkish. A live recording on Auto is heard as English until the language is clear (about half a minute of talking).

English is always there. The others need their speech model once, and it is downloaded when the first video needs it:

| Languages | Download |
| --- | --- |
| Punjabi, Hindi, Urdu and 35 more | 786 MB |
| Spanish, French, German and 21 more European languages | 488 MB |
| Arabic | 107 MB |

To have them ready beforehand, use **Settings → Speech models**. The model for Punjabi, Hindi and Urdu uses about 2 GB
of memory while it works, and is put away when it has been idle for a while.

Captions of Punjabi, Hindi and Urdu videos are in Roman letters, the way people type them in chats ("yaar ye kya ho
gaya"). Most languages written in Latin letters keep their own spelling, and the rest get English captions. Pick another
**Caption language** to change that. Chinese, Japanese, Thai and Hebrew can't be picked yet.

## Settings

Everything is set through environment variables, normally in a `.env` file next to this README.
[`.env.example`](.env.example) lists every setting with a short explanation. The ones that matter first:

| Setting | What it is for |
|---|---|
| `SULUCUT_AI_PROVIDER`, `SULUCUT_AI_MODELS`, `SULUCUT_AI_KEY` | The AI that picks clips and writes titles (or set it in the dashboard) |
| `SULUCUT_ACCOUNTS` | `1` makes everyone sign in. Use it on any server other people can reach |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional: Sign in with Google, and connecting YouTube |
| `SULUCUT_SMTP_*`, `SULUCUT_MAIL_FROM` | Optional: confirmation and password emails |
| `SULUCUT_DATA` | Where videos, clips and the database are kept (default `./data`) |

`.env`, the `secrets/` folder and all user data are ignored by git. Keep keys there, never in the code.

## Posting your clips

SuluCut can post finished clips for you, by hand, on a schedule, or by itself as they are made. Register your own app
with each network once, and people connect their accounts with one click. In **Settings → Connected apps**, press
**Set up** on each and follow the steps shown, or put the keys in `.env` (see [`.env.example`](.env.example) and
[DEPLOY.md](DEPLOY.md#connecting-youtube-instagram-and-tiktok)):

| Network | Where to make the app | Keys in `.env` |
|---|---|---|
| YouTube | Google Cloud console | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| Instagram | Meta for Developers | `SULUCUT_IG_APP_ID`, `SULUCUT_IG_APP_SECRET` |
| TikTok | TikTok for Developers | `SULUCUT_TIKTOK_CLIENT_KEY`, `SULUCUT_TIKTOK_CLIENT_SECRET` |
| X | X Developer Console (posting needs a paid X developer plan) | `SULUCUT_X_CLIENT_ID`, `SULUCUT_X_CLIENT_SECRET` |
| LinkedIn | LinkedIn Developers | `SULUCUT_LINKEDIN_CLIENT_ID`, `SULUCUT_LINKEDIN_CLIENT_SECRET` |
| Threads | Meta for Developers, Threads use case | `SULUCUT_THREADS_APP_ID`, `SULUCUT_THREADS_APP_SECRET` |

Until each network reviews your app, uploads may stay private and only test accounts can connect. Instagram and
Threads fetch each clip from your server, so they need SuluCut on a public https address. LinkedIn sign-ins last
60 days; SuluCut shows the date, then you press Connect again.

## Admins

This only matters with accounts switched on (`SULUCUT_ACCOUNTS=1`); without them you are the owner and can do
everything. An account is an admin only when the database says so. No email address is special in the code and no web request
can change a role. Do it on the machine that runs SuluCut:

```bash
python -m studio.admin grant you@example.com
```

`revoke` and `list` work the same way. The admin dashboard is at `/admin` and answers "not found" to everyone else.

## How it is built

| Part | What it is |
|---|---|
| `studio/` | The server: FastAPI, the clip pipeline, live recording, accounts |
| `studio/ai.py` | The only file that talks to an AI service. Add a provider here |
| `web/` | The pages: landing, sign-in, the app, the admin dashboard (plain HTML, CSS and JavaScript, no build step) |
| `tests/` | Tests that run against a throwaway copy of the app |
| `deploy/`, `Dockerfile`, `docker-compose.yml` | One-server deployment with PostgreSQL and automatic HTTPS |

Video work is done with `ffmpeg` and `yt-dlp`. Speech is transcribed with `sherpa-onnx` and NVIDIA's Parakeet
models (English, and 24 more European languages) and FastConformer Arabic model, released by NVIDIA under the Creative
Commons Attribution 4.0 licence (CC-BY-4.0). Punjabi, Hindi, Urdu and many others are heard with Meta's Omnilingual ASR
(Apache 2.0), run with `onnxruntime`; OpenAI's Whisper tiny (MIT) tells which language is spoken. The Arabic model was converted for sherpa-onnx with `tools/export_arabic_model.py`.
Data is kept per user: accounts in the database (SQLite on your own computer, PostgreSQL on a server), videos and
clips in each user's own folder. [AGENTS.md](AGENTS.md) is a short map of the code for contributors and AI coding
assistants.

## Where your videos and clips are kept

Everything SuluCut keeps is in one folder: videos, clips, recordings, creators, settings and the speech model. By
default it is the `data` folder inside SuluCut. **Settings, Storage** shows the folder and how much room its drive
has, opens it in one click, and lets you move it to another drive: choose the new folder, and SuluCut moves
everything there the next time it starts. If the drive is nearly full, SuluCut says so and stops taking new videos
until there is room. (`SULUCUT_DATA` in `.env` still works and takes priority.)

## Updating

SuluCut updates itself (**Settings, Updates, Update automatically**, on by default), with a git install, the `.exe` or
the ZIP. Or press **Update now** on the notice in the dashboard. An automatic update waits until nothing is recording or being made. **Update now** does not wait for videos: they carry
on after the restart. With a live recording it asks first. Either way, it keeps the old version if the
new one can't start. To do it by hand instead:

SuluCut checks GitHub once a minute while it runs. When a newer version is out, the dashboard shows a notice
within a minute or two (no restart needed), with what changed
and how to update: ask your AI coding assistant to do it (the notice has a sentence to paste), or run
`git pull && pip install -r requirements.txt` in the SuluCut folder and restart it (with Docker:
`git pull && docker compose up -d --build`). Your `.env`, keys and clips are not touched. Only the two commit ids
are sent to GitHub; set `SULUCUT_UPDATE_CHECK=0` to turn the check off.

## Deploy

[DEPLOY.md](DEPLOY.md) walks through a single server with Docker: the app, PostgreSQL, and Caddy for HTTPS.

```bash
docker compose up -d --build
```

## How it behaves under load

- The page asks the server one small question every few seconds. When nothing has changed, the answer comes
  straight from memory.
- Each person's videos wait in their own line and the lines take turns, so one person cannot hold everyone up.
- The server measures its own processor, memory and disk every second. Extra videos and recordings start only
  while there is room, wait briefly when it is nearly full, and continue the moment it frees up.
- There are no limits on upload size, video length, recordings, creators or storage unless you set them in
  `.env`. Five videos can be sent at once. Request sizes are always capped, so junk can't fill the memory.

## Tests

```bash
python tests/run.py
```

This starts a copy of the app on a spare port with an empty temporary data folder, runs the permission, abuse and
queue tests against it, then removes it. It needs no keys and never touches real data.

## Security

- With sign-in off, SuluCut listens on this computer only (`127.0.0.1`), refuses changes sent by other websites,
  and only answers to its own address. Do not expose it to the internet that way: turn accounts on.
- Passwords are stored only as salted scrypt hashes. Sessions are random tokens stored hashed; cookies are HTTP-only.
- Every route works out who is asking from the session, never from the request, so users only reach their own data.
- Only known video sites are fetched, and text from videos is treated as data when it is shown to the AI.
- Found a problem? Please report it privately through the repository's security advisories instead of opening a
  public issue.

## Using it responsibly

Clip videos you made, or have permission to use. You are responsible for the rights to what you download, clip and
post, and for following the terms of the sites you fetch from and post to.

## Credits and licence

SuluCut is based on [PeakCut](https://github.com/haziqahmedqasmi/peakcut) by Haziq Qasmi and its contributors, used
under the MIT licence. SuluCut has its own name, logo and design. It is a separate project: not made, run or endorsed
by PeakCut.

The code is under the [MIT licence](LICENSE). Caption fonts in `studio/fonts/` are under the SIL Open Font License or
the Apache licence, and the emoji in `studio/emoji/` under the MIT licence; the licence texts are in the same folders.
The speech models are NVIDIA's (CC-BY-4.0), Meta's (Apache 2.0) and OpenAI's (MIT).

# SuluCut V2.0 PRO MAX ULTIMATE: status report

Branch `feature/sulucut-v2-pro-max`. Nothing here is merged into `main` or deployed. Every line below says what the
code does today and how it was checked; nothing is marked done without a test run or a screenshot behind it.

## 1. Gap analysis (before V2)

SuluCut was already a working AI clipper (about 32,000 lines): FastAPI + FFmpeg + sherpa-onnx speech models, AI clip
finding with your own key, live stream recording and clipping, 22 caption styles with 4 animations, own style
editor, posting to YouTube/TikTok/Instagram/X, accounts with a private owner-and-friends mode, Docker + Caddy +
PostgreSQL deployment, 90+ test files.

| Area | Before V2 | Gap |
|---|---|---|
| Caption animations | Pop, Box, Fill, Plain | No bounce, karaoke sweep, typewriter, fade, slide, glow, rainbow, impact |
| Caption presets | 22 looks | Not the 20 named Pro looks; several differed only in colour |
| Punjabi captions | Gurmukhi heard by the speech model, but always written in Roman letters on the clip | No Gurmukhi caption font or caption language |
| Caption correction | None (only re-make with the AI) | No word-by-word editor, no timing edits |
| Caption files | None | No SRT / WebVTT / JSON |
| Clip score | One 0-100 number from the AI | Not explainable, no measured signals |
| Export | One H.264 MP4 at the clip's size | No H.265/WebM, sizes, frame rates, bitrate, progress, cancel |
| Private site | Owner + any number of friends, added from the server's terminal | No seat limit, no invite from the web |
| Look | Violet / cyan | No Silver V2 identity |
| Baseline tests | 2 of the suite failed here: both need the 480 MB speech model, which a fresh machine doesn't have | Environment, not code |

## 2. Final status

### IMPLEMENTED AND TESTED

| Feature | Evidence |
|---|---|
| 8 new caption animations drawn in the finished video (bounce, karaoke sweep, typewriter, fade, slide, neon glow, rainbow, impact) | `tests/test_pro_captions.py`: real libass frames; each animation's frames differ while the word comes in; words not yet said are hidden; karaoke uses `\kf` sweeps; rainbow gives a different colour per word |
| 20 Pro caption looks with the names in the brief | same test: all 190 pairs of looks render visibly different frames. Picture: `docs/images/pro-captions.png` |
| Punjabi in Gurmukhi, Hindi in Devanagari, Urdu right to left | same test: each script's font is used, letters are drawn and shaped, captions stay inside the frame, Urdu is laid out right to left. Pictures: `docs/images/captions-pa.png`, `-hi.png`, `-ur.png` |
| Word-by-word caption editor (change text, timing, split, join, delete, undo/redo, back to what was heard) | `tests/test_v2_end_to_end.py`: a word is corrected, the clip is re-made, the new MP4 shows it; words outside the clip and caption commands are refused/stripped. UI checked in Chrome at 1440 px and 390 px |
| SRT, WebVTT (each word timed) and JSON caption files | end-to-end test and over HTTP (`/api/jobs/{id}/clips/{id}/captions.srt|vtt|json`) |
| Virality Potential score 0-100 with 9 measured parts (hook, clarity, entertainment, dialogue, audio energy, visual interest from scene changes, context, pacing, standalone) and a note that it is not a promise of views | end-to-end test; shown in the clip dialog |
| Exports: MP4 H.264 / H.265, WebM; 720p, 1080p, 1440p, 4K; 24/30/60 fps or the same; optional bitrate; fast-start; progress; stop; retry; ffprobe check (opens, picture + sound, size, length, frame rate); no watermark; the clip is never touched | `tests/test_export.py` and over HTTP (export made, downloaded with its title as file name) |
| Two-person private studio (`SULUCUT_MAX_MEMBERS=1`): invite from `/admin` with a password shown once, second invite refused, disable frees the place, members can't see admin pages or each other's videos, no sign-up | `tests/test_members.py` |
| English speech to text, real model, word timestamps | end-to-end test: every word of a synthetic spoken sentence heard exactly, times in order, no repeated words |
| Real MP4 from the full pipeline | end-to-end test with ffprobe: H.264 + AAC, 1080x1920, correct length, valid frame rate, index first |
| Clip length presets (10-15 … 60-90 s) and a "lowest virality" setting on new videos | UI; the option is validated server side (0-100) |
| Silver V2 look (default) with Classic violet in Settings > Appearance; silver logo, README header, social preview | screenshots in Chrome (desktop and phone) |
| Benchmarks with 1, 2, 4, 6 clips at once | `docs/BENCHMARKS.md`, `tools/benchmark.py` |

### IMPLEMENTED BUT NOT FULLY TESTED

- **Leaving out clips under the "lowest virality" setting**: a short branch in `jobs.render_one`; not covered by a test.
- **Punjabi (Gurmukhi) caption language**: drawing is tested; turning the words into Gurmukhi goes through the AI
  translation step, which needs an AI key (none here).
- **Browser previews of the new animations** in the style editor: drawn in the browser to match the clip, checked
  only by looking.
- **Invite button on the admin page**: the API behind it is tested; the page itself was not opened in a browser.

### NOT YET IMPLEMENTED

- A CapCut-style **multi-track timeline** (several video/audio/text tracks, transitions, colour correction, rotate,
  speed, keyframes). SuluCut keeps its existing editing: trim/re-trim, layouts, cam placement, styles, headings.
- **Different caption styles for different parts of one clip**, **animated emoji inside captions** (emoji are
  supported in headings), **uploading your own fonts**.
- **Low-confidence words marked** in the editor: the current speech models don't report a confidence per word.
- **Faster-Whisper / WhisperX backends**: SuluCut keeps sherpa-onnx (one configurable model per language, already
  covering Punjabi, Hindi and Urdu); a Whisper backend can be added as another row in `fetch_model.MODELS`.
- **Native 4K drawing**: clips are drawn at 1080x1920; 1440p and 4K exports are scaled up and say so.
- **Apple sign-in** (Google sign-in already exists).

### BLOCKED BY EXTERNAL SERVICE OR CREDENTIALS

- **Workflow A (AI clipping of a gaming video) end to end**: finding clips needs an AI key; none was available
  here. The pipeline around it (speech, scoring, drawing, export) is tested above.
- **YouTube, Twitch and Kick downloads**: the build machine had no network access to those sites.
- **Real Punjabi, Hindi, Urdu and mixed-language speech samples**: no authorised recordings were available, and the
  built-in voice only speaks English. The models for these languages (Omnilingual 1B, 786 MB) were not downloaded.
- **Safari, iPhone and Edge**: only headless Chrome was available (desktop 1440 px and phone 390 px layouts checked).

### REQUIRES YOUR APPROVAL

- Merging this pull request into `main`.
- Silver as the default look (one line in `web/index.html`: `|| "silver"`; set it to `"violet"` to keep the old look by default).
- Deploying to your VPS / Railway, publishing a GitHub release, and uploading `docs/images/social-preview.png` as
  the repository's social preview (GitHub Settings > General).

## 3. Test results

`python tests/run.py` on the V2 branch, with the English speech model present: **98 of 99 test groups passed**
(2,114 counted checks). The one that did not, "Clean up" (`tests/test_clean.py`), counts the speech-model folder's
size and failed only because the run pointed `SULUCUT_MODELS` at the real 480 MB model; run on its own, as CI runs it,
it passes. The two groups that failed in the baseline run before any change ("no limits by default", "the speech
machine starts fresh") pass once the speech model is on the machine: they were never code failures.

## 4. The six workflows

| Workflow | How to check it | Status |
|---|---|---|
| A. AI clipping | Add a gaming video with an AI key set; clips come back scored, with Virality Potential | Pipeline tested; AI step blocked here (no key) |
| B. Pro captions | `python tests/test_v2_end_to_end.py` | Tested |
| C. Multilingual | Settings > Speech models > download Punjabi/Hindi/Urdu; add a video with that language; Edit words | English tested; other languages blocked (no samples) |
| D. Editing | Open a clip: Edit words, change the style or layout, re-trim, Export | Tested except the AI parts |
| E. Privacy | `python tests/test_members.py` (and the existing `tests/test_private.py`, `tests/test_permissions.py`) | Tested |
| F. VPS | DEPLOY.md, "A private studio for two people"; `docker compose up -d --build` | The existing CI job builds and starts the Docker image on every pull request (see the PR's checks); not deployed by me |

## 5. Testing it yourself

```
pip install -r requirements.txt
python -m studio.fetch_model                     # the English speech model, once (about 480 MB)
python tests/run.py                              # the whole suite on a throwaway copy
python tests/test_pro_captions.py --sheet pro.png   # a picture of all 20 looks
python tests/test_v2_end_to_end.py               # real speech -> Pro captions -> fix a word -> MP4 -> SRT
python tools/benchmark.py --clip-seconds 30      # this machine's numbers
```

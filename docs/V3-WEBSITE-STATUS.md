# V3 website upgrade — review only

This branch builds on `feature/sulucut-v2-pro-max` (PR #2, commit `d682615`).
It changes the signed-in studio in `web/index.html`, with the same FastAPI
routes, session permissions, saved projects, caption styles, and exports.
There is no new frontend build step, backend service, data migration, release,
or production deployment.

## What changed

- Home puts the video link and file upload first, with quick links to videos,
  caption styles and live clipping, plus three recent projects from the signed-in
  account's real sync response.
- All videos has title/clip/streamer search, status filtering, date sorting,
  result counts, and an explicit no-match state. Choosing a filter clears the
  selection, and Select all is limited to visible videos.
- Smaller screens have a quick navigation bar, safe-area spacing, larger touch
  targets, accessible drawer controls, and a repaired clip preview.
- Both Silver and Classic violet remain available; opening or reloading
  Settings → Appearance works directly.
- Loading and retry messages use the server state. Video progress no longer
  invents percentages. The existing studio controls still use their real API routes.

## Browser checks

The optional test starts a temporary local FastAPI server and uses generated
four-second MP4 and JPEG fixtures; no real accounts, provider keys or videos
are needed.

```sh
pip install playwright
playwright install chromium
python tests/test_v3_website.py
```

Headless Chromium passed at 390, 768 and 1440 pixels: dashboard, recent project
navigation, search, status and chronological sorting, safe selection, real
MP4 media and decoded metadata, caption editor and SRT, theme persistence, and
mobile drawer/navigation. JavaScript syntax and whitespace checks passed.
These are desktop-browser viewport tests, not native iOS Safari or Android devices.

## Boundaries

The existing V2 AI and speech engine is not replaced by this frontend upgrade.
Fresh AI-generated clips and live/social publishing require a configured engine
and providers. The suite skips the real-speech end-to-end test when the English
speech model is absent. See the pull request for the before/after suite results.

The public ChatGPT site and production deployment are deliberately untouched;
a static site alone cannot provide the FastAPI processing service.

# SuluCut V4 — Instagram Reels Captions PRO MAX (review candidate)

This is an incremental upgrade on `feature/instagram-ai-captions-pro-max` (PR #4,
5a5d383), itself based on the V3 website. It does not replace SuluCut, change
accounts, change the clipping algorithms, deploy, or publish a release.

## Editing

Open **Instagram Reels Captions** in the existing studio (`/app/instagram` or
`/app/instagram-captions`). The same FastAPI app runs in the existing Windows
launcher; no browser-only mockup or external AI service is required.

- Drop or pick a full recording. Leave automatic captions enabled to use the
  existing pinned, local Faster-Whisper engine, or turn it off to edit first.
  Generate captions later. Silent video is accepted for manual editing.
- Select a project. The canvas contains wallpaper, video, timed speech captions,
  and up to twelve independent text layers. Select a layer in the right panel,
  drag its outline, drag the corner to resize, or edit normalized coordinates.
  Transform handles can be hidden; selected objects snap to canvas center.
- Select Wallpaper: upload a JPG, PNG, or WebP (20 MB / 24 megapixels), or select
  a solid color or two-color gradient. Position, size, fit/fill/stretch, blur,
  brightness, opacity and dark overlay are independent of source audio.
- Move/resize the video, change its fit/crop-to-fill, rotation, opacity, border,
  visibility, lock and ordering. The audio remains even if the picture is hidden.
- Use the existing 30 caption styles; move the caption box, change its width,
  height and rotation. Edit word timings, regenerate selected speech, change
  fonts, animation, colors, and subtitle position. Undo/redo covers layout edits.
- Add a headline or creator name, edit or duplicate that text layer, set
  start/end times, color, font, outline, background, rotation, opacity and fade.
- Use one of ten starter layouts or save your own template. Templates can be
  duplicated, updated, deleted, and imported/exported as JSON. Apply a template
  to a new uploaded video to retain layout and styling. No source, transcript,
  file path, or wallpaper image bytes are included in exported templates; upload
  the wallpaper again on the new project. Projects themselves retain wallpapers.
- Rename, autosave/reopen, or duplicate projects. Playback has actual original
  audio, seek, waveform zoom, play/pause, mute, and safe-area guides. Space toggles
  playback and Ctrl/Cmd-Z undoes an edit when not entering text.
- Export the complete duration. Default 1080 x 1920, 30 FPS; alternative aspect
  ratios, custom even dimensions, 60 FPS and original rate are supported. Export
  uses FFmpeg H.264/AAC (silent source stays silent), libass complex script
  shaping, cancellable progress, validation, and a private MP4 download.

## Compatibility and safeguards

The scene stores percentages of the canvas with a validated schema. Existing
Instagram project files without a scene still render using their legacy renderer
until they save the V4 scene. Only Instagram endpoints, navigation label, and the
request-size gate for wallpaper were changed in the shared server and page.
Project and template data are kept under the existing authenticated user folder.
Wallpaper bytes are decoded and rewritten to PNG; path and script strings are not
accepted as filters. Media and templates have bounded sizes, layers, and queues.
The original source is never edited or shortened. A 30-minute limit remains the
default, configurable via `SULUCUT_INSTAGRAM_MAX_SECONDS`.

## Verification / limitations

Run `python tests/run.py` and `python tests/test_instagram_v4.py`.
For the new browser test, install Chromium and Playwright, then set
`SULUCUT_IG_BROWSER_TEST=1` (optionally `SULUCUT_CHROMIUM` to an executable).
The test produces a real 4-second 1080 x 1920 MP4 with owned synthetic landscape
video, wallpaper, headline, creator name, and four manually supplied native-script
captions. It checks ffprobe, duration, audio envelope, wallpaper/video pixels,
text regions, private accounts, template reuse and project duplication. At
390px and 1440px browser widths it checks the canvas geometry, real video decode,
preview/encoded color checkpoints and saved text edits. The separate
`test_instagram.py` and `test_instagram_http.py` also passed with a real pinned
Whisper base model (16/16 synthetic English words in the first test). All 30
presets produced different encoded frame hashes. These tests are not an ASR
accuracy benchmark for natural speech. See the prior `INSTAGRAM-TEST-REPORT.md`
for the previously measured native language limitations; Punjabi, Hindi, Urdu
and natural code-switching still need accuracy improvements and a larger corpus.

Known gaps: the browser approximates libass typography/animations; pixel tests
verify position/color, not bit-exact animated glyphs. Extreme rotated or small
caption bounds can clip text. Wallpaper is always the base layer, and its image
is not a reusable asset library. Independent crop handles, rounded corners,
video drop shadow, animated text other than fade, true multi-track timeline,
resumable multipart upload and arbitrary script transliteration (Shahmukhi) are
not implemented in this review. 30-minute production load, native iPhone Safari,
actual Windows 11 / GTX 1650 hardware, and signed installation need further
verification. No production deployment or signing is included.

For hosting / existing installer details see `INSTAGRAM-CAPTIONS.md`. Do not
merge, deploy, or publish a release until the owner approves.

# Changelog

## V2.0 PRO MAX ULTIMATE (2026-12-20, not released yet)

Added
- 8 caption animations drawn in the finished video: bounce, karaoke sweep, typewriter, fade, slide, neon glow, rainbow, impact.
- 20 Pro caption looks: Viral Hype, Bold Bounce, Gaming Pro, Clean Minimal, Cinematic White, Premium Yellow, Karaoke
  Glow, Single Word, Word Pop, Podcast Pro, Neon Outline, Rainbow Highlight, Creator Classic, TikTok Bold, Streamer
  Impact, Typewriter, Dynamic Box, Subtle Fade, Comic Impact, Premium Silver.
- Punjabi (Gurmukhi) as a caption language, drawn with Noto Sans Gurmukhi.
- Caption word editor in the clip dialog; `cap_words` on a clip; `GET .../words`.
- Caption files: `GET /api/jobs/{job}/clips/{clip}/captions.srt|vtt|json`.
- Virality Potential score (`studio/virality.py`), shown with its nine parts; "Lowest virality" setting for new videos.
- Exports (`studio/export.py`): `POST/DELETE /api/jobs/{job}/clips/{clip}/exports`, retry; `SULUCUT_EXPORT_SLOTS`.
- `SULUCUT_MAX_MEMBERS`; `GET/POST /api/admin/members`; Invite on the admin page.
- Silver theme (default) and Settings > Appearance; silver logo variants; README header and social preview images.
- Clip length presets on new videos.
- `tools/benchmark.py`, `docs/BENCHMARKS.md`, `docs/V2-STATUS.md`.
- Tests: `test_pro_captions.py`, `test_export.py`, `test_members.py`, `test_v2_end_to_end.py`.

Changed
- What's new rewritten for V2 (`WN_VER` and `config.RELEASE`: 2026-12-20).

Nothing was removed. Existing clips, styles, accounts and settings are unchanged; no database migration is needed
(new data lives in each video's own `job.json` and `loudness.json`). To go back, check out `main` again: V2's extra
fields are ignored by the older code.

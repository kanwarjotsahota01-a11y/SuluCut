# Instagram AI Captions — Pro Max review candidate

This is a separate tool added to the existing V3 SuluCut studio. From the same
Windows app or the existing signed-in website, open **Instagram AI Captions**.
YouTube AI Clipping and Live Stream Clipping continue using their existing
speech engines, processing queues, UI and stored jobs.

## Use it

1. Start the existing SuluCut installation. Open Instagram AI Captions.
2. Choose a personal MP4, MOV, MKV, WebM or M4V recording, accuracy mode and
   spoken language (Auto, Punjabi, Hindi, Urdu, English).
3. Upload and listen. The first use of a mode downloads its pinned local
   multilingual model. Playback uses a browser-compatible preview; the source
   video is not overwritten.
4. Review uncertain words (outlined in red), correct text and timestamps,
   split/merge words, replace text, recheck a selected consecutive time range,
   undo/redo and optionally transliterate to Roman letters. The editor saves
   changes to the project, not to the original recording.
5. Choose one of the 30 preset looks or customize font, weight, colors,
   outline, shadow, background, opacity, alignment, position, words per line,
   line/letter spacing, animation speed and intensity. Enable Drag captions
   to reposition in the video preview. Guides are only visual approximations.
6. Export the full video: MP4 H.264/AAC, 9:16 1080x1920 at 30 FPS by default.
   You can select 720p, 1440p, 4K, 60 FPS or original frame rate and other aspect
   ratios. The picture is fitted within the frame rather than cropped. Download
   SRT/VTT/TXT separately if you want editable subtitles.

No video link or paid AI key is needed. The tool never selects highlights or
shortens the video. The final render uses libass, including complex-script
shaping. The HTML preview approximates the export animations rather than using
the exact libass rasterizer. Color emoji availability depends on installed fonts;
animated emoji artwork is not added. Presets are original combinations of
typography, color, layout and animation behavior, not 30 separate animation
engines. A spatial gradient is represented as an animated color transition.

## Windows 11

Keep your existing SuluCut install and data. For this review candidate,
back up your installation, including `.env`, `storage.json` and the configured
data folder. If installing a ZIP, use the existing INSTALL-WINDOWS.bat in the
reviewed project on a separate test copy before upgrading a live installation.

- GTX 1650 Max-Q 4 GB: Fast and Balanced try CUDA int8_float32 when the
  CTranslate2 CUDA runtime is actually available; otherwise CPU int8.
  Maximum Accuracy uses CPU int8, so it does not attempt to fill the 4 GB GPU.
- Faster-Whisper base (Fast, 145 MB weights), small (Balanced, 484 MB), medium
  (Maximum, 1.53 GB). Maximum runs a second decode with a larger beam and
  compares words and timings. Native-script verification for Punjabi/Hindi/Urdu
  uses the pinned Omnilingual model (~1.03 GB additional weights) when available.
  Quiet input receives bounded gain in recognition only. Changing language
  can improve accuracy; Auto is not always correct.
- Models are pinned to publisher revisions and SHA-256 weight hashes.
  Text model assets have pinned Git blob hashes. Cached model files are
  checked before loading; wrong-size or damaged files are refused.
- Offline mode: after models have successfully downloaded, set
  `SULUCUT_INSTAGRAM_OFFLINE=1`. Local audio is processed in memory on the
  machine running SuluCut. Download cancellation may have to wait for the
  model transfer to return; decoding and rendering honour cancellation.
- FFmpeg needs H.264 encoding, AAC and libass. CUDA acceleration is for
  recognition when compatible; export currently uses CPU libx264 for reliable
  quality. GPU/NVENC performance and Windows installation were not measured
  in the Linux development workspace.
- One Instagram job runs at a time, protecting RAM/VRAM on the user's laptop.
  Cancelled/interrupted jobs can be retried. Scheduled jobs are independent
  from existing jobs; they do not replace the original fair queue.

## Website / remote backend

This is a real FastAPI feature, not a static hosting demo. Use the existing
deploy architecture and the same authenticated studio, with a persistent
data volume and FFmpeg. If your browser opens the existing app served by a
remote machine, processing occurs there; the laptop can be off. A static Site
or Vercel landing page by itself cannot run Whisper or render the MP4.

For a private deployment enable SULUCUT_ACCOUNTS=1 and the existing private
studio/member settings. Uploaded media, preview, project JSON, caption data and
export are under the signed-in user's data directory, so authentication and
existing storage caps are used. Do not expose the data directory as a public
static folder. Requests are bounded by the existing upload cap, the new
Instagram cap (default 2048 MB), the maximum duration (default 30 minutes) and
processing queue (default eight queued/active jobs). Cloud proxy upload limits
may be lower: this version uses a single multipart upload, not resumable
chunks. For large recordings use local Windows or configure a suitable proxy.
Allow additional temporary disk for audio, original, preview, rendered MP4 and
models. Interrupted rendering output and extracted WAV files are removed; the
project stays for retry.

Suggested starting server: 4–6 vCPUs, 12–16 GB RAM, at least 30 GB free on the
persistent media/model volume. The first model download needs internet
access; subsequent recognition runs locally on cached assets. For one user
with six videos, jobs are queued, not all processed simultaneously. More
capacity or acceleration is required for fast concurrent 4K exports. Operating
cost depends on the provider: estimate VM monthly price plus persistent storage
and network egress, with no per-minute paid transcription API charge.
Avoid promising free 24/7 cloud AI processing.

## Existing Windows update system

For installed Windows copies the existing Settings → Updates screen keeps
automatic checks, Check for updates, release notes/version comparison,
download stage and user-initiated installation. No automatic installation is
allowed on Windows. A source checkout must be manually updated with reviewed
git changes, not overwritten by the installer.

The signed installer mechanism is fail-closed:
- Configure the verified publisher Ed25519 public key PEM using
  `SULUCUT_UPDATE_PUBLIC_KEY_FILE` (public key obtained separately, not from
  the same untrusted update).
- The published GitHub release must contain `sulucut-update.json` and
  `sulucut-update.sig`, signed by that publisher, plus the matching
  Authenticode-signed SuluCut installer. The manifest version, filename,
  exact size and SHA-256 must match; Windows verifies the trusted signature
  and signer thumbprint. Only HTTPS GitHub release hosts are accepted.
- `tools/sign_windows_update.py` creates detached metadata locally for an
  already signed installer. Keep the private key outside the repository and
  never commit credentials. An authorized maintainer must perform the actual
  Authenticode signing and release publication. No certificate/private key
  was available for this review.
- The approval opens the existing interactive NSIS wizard in the installed
  directory, after running Instagram jobs and other work have finished.
  Failure to verify or download leaves the running app intact. Full
  installation rollback after the external wizard begins is not yet automated;
  retain a known-good previous signed installer and a data backup.
- The Windows installer retains the existing identity/shortcuts,
  detects an existing install folder from the registry and checks x64.
  The separate PR workflow builds and checks an **unsigned review candidate**,
  only as a CI artifact, never a release or deployment.

No changes here are a production deployment, merge or release. See
[verification report](INSTAGRAM-TEST-REPORT.md).

**Local review package:** no GitHub remote is embedded until a real upstream
commit and publisher-signed release exist. Use the review ZIP/patch to inspect
and test in an isolated environment. The unsigned installer is not trusted
for production. Do not bypass Windows security warnings.

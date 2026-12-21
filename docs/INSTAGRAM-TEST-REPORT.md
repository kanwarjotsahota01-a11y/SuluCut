# Instagram captions — verification report (review candidate)

Baseline: existing V3 website / PR #3, commit
`7a837ec38347b65b7333137292f3841e3451ae3f`. Files were retrieved at that commit
and verified against Git blob IDs. Original app dependencies were installed
before rerunning the baseline.

## Verified on the development machine

- Baseline existing `python tests/run.py`: 99 groups, 94 passed, 4 failures,
  one speech-model skip. Prior failures: ONLINE-SULUCUT and social-network
  tests (missing SOCKS proxy dependency), no-limit recording and speech worker
  (original speech model unavailable). V3 PR documented the same groups.
- Real FFmpeg export tests: all 30 preset renders produced different frame
  hashes and visible multilingual caption pixels; source MP4/MOV unchanged.
  Verified H.264/AAC 1080x1920 at 30 FPS and complete duration through ffprobe.
- Actual CPU Whisper base, cached and offline: synthetic English spoken clip,
  16/16 normalized reference words, approximately 3.2 s recognition on a
  6.015 s input; first export measured 1.94 s and 6.016 s output.
- Actual CPU Whisper medium, cached maximum mode: same 16/16 words,
  two passes, approximately 31 s including checksum and model load. This is a
  small synthetic test, not a general accuracy guarantee. Balanced (small)
  also recognized all 16 words; initial verification/download/load and decode
  took 35.4 s. This first-use figure is not directly comparable to warm runs.
- Authenticated HTTP test: real offline speech through MOV upload, private
  project access, cross-site request rejection, edit/save, full MP4 render,
  SRT/VTT retrieval and deletion. Another signed-in account could not read,
  enumerate or download the other account's video.
- Signed metadata test: cryptographic verification of a generated test Ed25519
  signature, tampered manifest rejection, untrusted URLs and bad installer
  checksum rejection. No actual Windows installer was executed locally.
- HTML/JavaScript syntax and Python compilation checked. Chromium browser
  binary was initially missing. A verified Debian package was downloaded and
  extracted, but starting Chromium failed because this execution environment
  disallows its process singleton socket. Playwright download also failed.
  The PR's candidate workflow includes Chromium tests for the new editor.
- The original speech engine and YouTube/Live source files are unchanged. The
  after-change full regression suite also completed with 99 groups, 94 passed,
  four identical pre-existing failures and one skip. No new failing group.

## Native script and natural speech evaluation

Source: Google FLEURS, [dataset card](https://huggingface.co/datasets/google/fleurs),
CC BY 4.0. Validation samples (audio converted to portrait test videos with a
solid background, not original camera footage). The dataset provides human
reference transcripts; the references were not independently re-transcribed
by a human reviewer here. Word error rate (WER): word-level edit distance
divided by reference word count after Unicode NFKC, case folding and punctuation
normalization. A writing-system change can result in a very high WER.

Initial real recordings exposed a serious limitation: the medium Whisper
model correctly detected Punjabi but wrote Devanagari, resulting in 100% WER
against Gurmukhi. Added script-aware independent local Omnilingual verification
and bounded gain for abnormally quiet audio, and reran the evaluation.
A direct independent native Punjabi acoustic decode generated Gurmukhi
with the reference's words, apart from a compound split. Changed words are
flagged, not described as human-verified.

Sample identifiers: pa_in validation 1577, hi_in validation 1607,
ur_pk validation 1545, en_us validation 1578. These are just one recording per
language. A concatenated multilingual test is not a naturally code-switched
conversation. No general benchmark or perfect-accuracy claim is supported.

Measured final results (lower WER is better; all samples are very short):

| Sample | Duration | Fast WER | Maximum WER | Maximum CPU wall time |
|---|---:|---:|---:|---:|
| Punjabi | 4.38 s | 100% | 18.2% | 56.75 s |
| Hindi | 7.67 s | 100% | 54.5% | 59.03 s |
| Urdu | 6.60 s | 42.9% | 21.4% | 68.61 s |
| English | 5.67 s | 90.0% | 50.0% | 35.52 s |
| Concatenated multilingual | 23.30 s | Not measured | 54.3% | 84.25 s |

The high error rates, especially Hindi/English and mixed speech, mean the
accuracy goal is **not met for production use**. The maximum mode helped these
samples but can be slow, especially for the additional native-script model.
Review uncertain captions manually. A 3-second silent WAV returned zero words.
A synthetic fast English sample with added noise, tone and silence contained
all 16 reference words, with one flagged word. These limited synthetic cases
are not substitutes for real recordings with background music or varied accents.

## Reproduce

```sh
python tests/run.py
python tests/test_instagram.py
# With a locally cached, verified base model:
SULUCUT_IG_TEST_MODEL_CACHE=/path/to/cache python tests/test_instagram.py
SULUCUT_IG_TEST_MODEL_CACHE=/path/to/cache python tests/test_instagram_http.py
# Optional installed Chromium:
SULUCUT_IG_BROWSER_TEST=1 SULUCUT_IG_TEST_MODEL_CACHE=/path/to/cache python tests/test_instagram_http.py
```

The tests use throwaway accounts/data; no real user data or API keys are used.
The existing NSIS packaging script compiled an actual Windows installer locally
(NSIS 3.11 from signed Debian packages). It is an **unsigned review artifact**,
not a verified production install. The review-only CI workflow builds Windows assets and tests installation when
its hosted runner is available. Actual Windows 11/GTX 1650, native Safari,
natural code-switching, varied accents, long-form/noisy/background-music
accuracy, verified signed releases and installer rollback still require
device/system testing. No release has been published.

## Git and distribution status

The original V3 source was reconstructed and verified against the remote Git
blob IDs. The API integration initially refused branch creation (HTTP 403);
the isolated feature branch was subsequently created using the authenticated
GitHub website. Check GitHub for the final branch and pull-request status.
No merge, deployment or release was made. The patch applies to the original V3 commit. Local review archives use a local
commit, are not signed, and are not production update releases. The review
package does not point to a GitHub remote for automatic updates.

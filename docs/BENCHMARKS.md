# Benchmarks

Measured with `tools/benchmark.py` on the machine the V2 upgrade was built on: **2 CPU cores,
no graphics card, 8 GB RAM**, Python 3.13.18. This is smaller than the 6 vCPU / 12 GB VPS SuluCut V2
targets, so read these as a floor: run the same script on your server for its own numbers.

```
SULUCUT_MODELS=<folder with the speech model> python tools/benchmark.py --clip-seconds 30 --out benchmark.json
```

The test video is made by the script (ffmpeg's built-in voice over a 1920x1080 test picture, 30.6 s),
so nothing is downloaded and the numbers can be repeated.

## Speech to text (English model, CPU)

| Audio | Time | Speed | Words |
|---|---|---|---|
| 30.6 s | 4.14 s | 7.4x real time | 105 |

## Clips drawn at the same time (30 s each, "Viral Hype" Pro captions, 1080x1920)

| Clips at once | Finished | Total time | Per clip | Peak memory |
|---|---|---|---|---|
| 1 | 1/1 | 22.6 s | 22.6 s | 1238.7 MB |
| 2 | 2/2 | 41.5 s | 20.7 s | 1319.5 MB |
| 4 | 4/4 | 85.6 s | 21.4 s | 1416.3 MB |
| 6 | 6/6 | 127.1 s | 21.2 s | 1537.8 MB |

On 2 cores the time per clip stays the same however many run together: the processors are full with one clip, so
more at once only wait their turn. Memory grows slowly (about 60 MB per extra clip), so six at once queue safely on
12 GB instead of crashing. Peak memory includes the English speech model, which stays loaded (about 1.2 GB of it).
More cores should make each clip quicker; measure it on the VPS rather than assuming a number.

## Exports of one 30 s clip

| Export | Time | Size |
|---|---|---|
| mp4-h264 1080p | 9.5 s | 14.27 MB |
| mp4-h265 1080p | 39.8 s | 7.23 MB |
| webm 720p | 24.4 s | 3.94 MB |

H.265 and WebM are slower to make and smaller to send; H.264 is the quick one. Keep `SULUCUT_EXPORT_SLOTS=1` on a
small server so exports never slow down clips being made.

## Limits of these numbers

- No graphics card was available, so GPU speech recognition and hardware encoding were not measured.
- The test picture is harder to compress than most real videos; real clips are usually smaller and a little quicker.
- Downloading from YouTube, Twitch or Kick was not part of the benchmark (no network access to those sites here).

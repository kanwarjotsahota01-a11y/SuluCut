#!/usr/bin/env bash
# Build the downloads:  dist/SuluCut-<version>.zip  (Windows, Mac, Linux)
#                       dist/SuluCut-Setup-<version>.exe  (Windows installer)
#
#   bash packaging/build.sh            version from config.RELEASE (2026-12-17 -> 2026.12.17)
#   bash packaging/build.sh 2026.12.17
#
# Needs python3, zip support (Python's own) and makensis (sudo apt install nsis, or brew install makensis).
# The GitHub workflow .github/workflows/release.yml runs this and puts both files on a GitHub release.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="${1:-$(python3 -c 'import re; print(re.search(r"RELEASE = \"(\d{4})-(\d{2})-(\d{2})\"", open("studio/config.py").read()).expand(r"\1.\2.\3"))')}"
VERSION="${VERSION#v}"
BUILD="$ROOT/build"
STAGE="$BUILD/SuluCut"
DIST="$ROOT/dist"
rm -rf "$BUILD" && mkdir -p "$STAGE" "$DIST"

echo "  Collecting the files of SuluCut $VERSION"
# every file git knows about, plus new ones that are not ignored (never .env, data, keys or .venv)
git ls-files -co --exclude-standard -z | while IFS= read -r -d '' f; do
  case "$f" in build/*|dist/*) continue ;; esac
  [ -f "$f" ] || continue
  mkdir -p "$STAGE/$(dirname "$f")"
  cp -p "$f" "$STAGE/$f"
done
# Windows reads .bat files with Windows line endings; Mac and Linux scripts need plain ones
python3 - "$STAGE" <<'PY'
import pathlib, sys
for f in pathlib.Path(sys.argv[1]).rglob("*"):
    if f.suffix.lower() in (".bat", ".sh", ".command"):
        b = f.read_bytes().replace(b"\r\n", b"\n")
        f.write_bytes(b.replace(b"\n", b"\r\n") if f.suffix.lower() == ".bat" else b)
PY
# which repository and commit this was made from, so the installed copy can update itself without git
python3 - "$STAGE" "$VERSION" <<'PY'
import json, os, pathlib, re, subprocess, sys
stage, version = pathlib.Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, ".")
repo = os.environ.get("GITHUB_REPOSITORY", "")
if not re.fullmatch(r"[\w.\-]+/[\w.\-]+", repo):
    from studio.config import github_repo
    repo = github_repo(pathlib.Path("."))
# A verified source mirror may pin the original remote commit rather than its local snapshot commit.
commit = os.environ.get("SULUCUT_BUILD_COMMIT") or subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if not re.fullmatch(r"[0-9a-f]{40}", commit):
    raise SystemExit("The build commit is not a valid full Git SHA.")
files = sorted(p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file())
(stage / "sulucut-build.json").write_text(json.dumps({"repo": repo, "commit": commit, "version": version, "files": files}, indent=1))
print("   made from", repo or "(no GitHub repository: it won't update itself)", commit[:7])
PY
chmod +x "$STAGE"/*.sh "$STAGE"/*.command 2>/dev/null || true

echo "  Making the ZIP"
python3 - "$BUILD" "$DIST/SuluCut-$VERSION.zip" <<'PY'
import os, stat, sys, zipfile
build, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for top, dirs, files in os.walk(os.path.join(build, "SuluCut")):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(top, name)
            arc = os.path.relpath(full, build)
            info = zipfile.ZipInfo.from_file(full, arc)
            run = name.endswith((".sh", ".command"))
            info.external_attr = ((0o755 if run else 0o644) | stat.S_IFREG) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(full, "rb") as f:
                z.writestr(info, f.read())
print("  ", out, round(os.path.getsize(out) / 1e6, 1), "MB")
PY

if command -v makensis >/dev/null 2>&1; then
  echo "  Making the Windows installer"
  makensis -V2 -DVERSION="$VERSION" -DSRC="$STAGE" -DOUT="$DIST/SuluCut-Setup-$VERSION.exe" packaging/windows/sulucut.nsi
  echo "   $DIST/SuluCut-Setup-$VERSION.exe $(du -h "$DIST/SuluCut-Setup-$VERSION.exe" | cut -f1)"
else
  echo "  makensis is not installed, so no .exe this time (sudo apt install nsis)"
fi
echo "  Done: $DIST"

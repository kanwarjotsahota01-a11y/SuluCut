"""Your own SuluCut, opened from anywhere: ONLINE-SULUCUT.bat (or `python -m studio.online`).

Nothing is copied to a server. Cloudflare's free tunnel program makes a web link that leads to this computer, for as
long as this window is open. While it is open SuluCut asks everyone to sign in, and nobody can make an account by
themselves: only you, and the friends you add here, get in. When the window closes SuluCut is private again.

How the two halves talk: this window writes the link and a counter into online.json, in SuluCut's data folder, every few
seconds. The running SuluCut watches that file (watch, below), starts itself again with sign-in on when a link appears,
and goes back to normal when the file is gone or the counter has stopped."""
import getpass
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import sqlalchemy as sa

from . import config, db

FILE = config.DATA_DIR / "online.json"
LINK = re.compile(r"https://(?!api\.)[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")
BEAT, LOOK, GONE_AFTER = 4, 2, 60            # seconds: how often this window says "still here", how often that is read, and when it counts as closed
RELEASE = "https://api.github.com/repos/cloudflare/cloudflared/releases/latest"


# ================================================================ inside the running SuluCut
class Watch:
    """Which link SuluCut should be open on right now, judged from what the file said each time it was read."""
    def __init__(self, online: str):
        self.online, self.beat, self.since = online, None, 0.0

    def want(self, got, spent: float = LOOK) -> str:
        """`got`: (link, counter), None when there is no file, "?" when it could not be read this time."""
        if got == "?":
            return self.online
        if not got:
            self.beat, self.since = None, 0.0
            return ""
        link, beat = got
        moved = self.beat is not None and beat != self.beat
        # counted in looks, not by the clock, so a computer that slept does not think the window was closed
        self.since = 0.0 if moved or self.beat is None else self.since + spent
        self.beat = beat
        if self.online:
            return "" if self.since >= GONE_AFTER else link
        return link if moved else ""            # a file left behind by an old window never changes, so it opens nothing


def read():
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return (d["link"], d["beat"]) if LINK.fullmatch(d["link"]) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        return "?"


def watch(restart, busy_updating=lambda: False):
    """Runs for as long as SuluCut does. A real server (sign-in switched on in .env) has its own address: not watched."""
    if (config.ACCOUNTS and not config.ONLINE) or config.env("SULUCUT_AUTO_RELOAD") == "1" or Path("/.dockerenv").exists():
        return

    def loop():
        w = Watch(config.ONLINE)
        while True:
            time.sleep(LOOK)
            link = w.want(read())
            if link != config.ONLINE and not busy_updating():
                if link:
                    os.environ["SULUCUT_ONLINE"] = link
                else:
                    os.environ.pop("SULUCUT_ONLINE", None)
                restart()
                return
    threading.Thread(target=loop, daemon=True).start()


# ================================================================ who may come in
def owner():
    """The account everything on this computer already belongs to."""
    from . import auth
    return auth.get_user(auth.local_user().id)


def set_owner(email: str, password: str):
    from . import auth
    u, email = owner(), email.strip().lower()
    if not auth.EMAIL_RE.match(email):
        raise auth.AuthError("Enter a valid email address.")
    if len(password) < 10:
        raise auth.AuthError("Use a password of at least 10 characters: this one opens your whole SuluCut.")
    auth._check_password_rules(password)
    with db.engine.begin() as c:
        if c.execute(sa.select(db.users.c.id).where(db.users.c.email == email, db.users.c.id != u.id)).first():
            raise auth.AuthError("A friend already uses that email.")
        c.execute(db.users.update().where(db.users.c.id == u.id).values(email=email, password_hash=auth.hash_password(password)))
        c.execute(db.sessions.delete().where(db.sessions.c.user_id == u.id))
    auth.forget(u.id)


def owner_from_settings() -> str:
    """On a server you can't type into (Railway): SULUCUT_OWNER_EMAIL and SULUCUT_OWNER_PASSWORD, set in its
    settings, become the owner's sign-in. Only changed when they differ from what is saved. Says what happened."""
    from . import auth
    email = (config.env("SULUCUT_OWNER_EMAIL") or "").strip().lower()
    password = config.env("SULUCUT_OWNER_PASSWORD") or ""
    if not email and not password:
        return ""
    u = owner()
    if u.email == email and u.password_hash and auth.verify_password(password, u.password_hash):
        return "same"
    try:
        set_owner(email, password)
        return "set"
    except auth.AuthError as e:
        return f"error: {e}"


def _new_password() -> str:
    letters = "abcdefghjkmnpqrstuvwxyz23456789"                     # without the ones that look alike
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(4))


def add_friend(email: str, name: str = "") -> str:
    """Make (or bring back) a friend's account. Returns the password to send them."""
    from . import auth
    email, password = email.strip().lower(), _new_password()
    with db.engine.connect() as c:
        old = c.execute(sa.select(db.users).where(db.users.c.email == email)).first()
    if old:
        if old.id == owner().id:
            raise auth.AuthError("That is your own email.")
        if old.disabled and config.MAX_MEMBERS:
            with db.engine.connect() as c:
                if auth.members_full(c):
                    raise auth.AuthError(auth.seats_note())
        with db.engine.begin() as c:
            c.execute(db.users.update().where(db.users.c.id == old.id).values(password_hash=auth.hash_password(password), disabled=False))
            c.execute(db.sessions.delete().where(db.sessions.c.user_id == old.id))
        auth.forget(old.id)
        auth.mark_verified(old.id)
        return password
    u, _ = auth._create(email, name, password_hash=auth.hash_password(password))
    auth.mark_verified(u.id)
    return password


def friends() -> list:
    me = owner().id
    with db.engine.connect() as c:
        return list(c.execute(sa.select(db.users).where(db.users.c.id != me).order_by(db.users.c.created_at)))


def remove_friend(uid: str):
    """They are signed out and can't come back in. Their clips stay until you delete the account in the admin dashboard."""
    from . import admin
    admin.set_disabled(owner(), uid, True)


# ================================================================ Cloudflare's tunnel program
def _asset() -> str:
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if os.name == "nt":
        return "cloudflared-windows-amd64.exe"                      # also runs on Windows for ARM
    if sys.platform.startswith("linux"):
        return "cloudflared-linux-" + ("arm64" if arm else "amd64")
    return ""


def program(say=print) -> str:
    """Where cloudflared is. The first time it is fetched from Cloudflare's own GitHub page, checked against the
    fingerprint published there when GitHub gives one; a file that doesn't match is thrown away."""
    here = config.DATA_DIR / "tools" / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    if here.is_file():
        return str(here)
    if shutil.which("cloudflared"):
        return shutil.which("cloudflared")
    name = _asset()
    if not name:
        raise RuntimeError("Install Cloudflare's tunnel program first:  brew install cloudflared")
    say("  Getting Cloudflare's free tunnel program (once, about 50 MB)...")
    r = httpx.get(RELEASE, timeout=30, follow_redirects=True)
    r.raise_for_status()
    a = next((x for x in r.json()["assets"] if x["name"] == name), None)
    if not a:
        raise RuntimeError("Cloudflare's tunnel program wasn't found on its download page. Try again later.")
    want = str(a.get("digest") or "")
    here.parent.mkdir(parents=True, exist_ok=True)
    part, h = here.with_name(here.name + ".part"), hashlib.sha256()
    with httpx.stream("GET", a["browser_download_url"], timeout=120, follow_redirects=True) as s, open(part, "wb") as f:
        s.raise_for_status()
        for block in s.iter_bytes(1 << 18):
            h.update(block)
            f.write(block)
    if (want.startswith("sha256:") and h.hexdigest() != want[7:]) or part.stat().st_size < 5_000_000:
        part.unlink()
        raise RuntimeError("The download was damaged, so it was not used. Try again.")
    part.chmod(0o755)
    os.replace(part, here)
    return str(here)


class Tunnel:
    def __init__(self, exe: str, port: int):
        blank = config.DATA_DIR / "tools" / "tunnel.yml"           # its own empty settings: a tunnel set up for something else is left alone
        blank.parent.mkdir(parents=True, exist_ok=True)
        blank.write_text("{}\n", encoding="utf-8")
        self.link, self.said, self.ready = "", [], threading.Event()
        how = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        self.proc = subprocess.Popen([exe, "tunnel", "--config", str(blank), "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", errors="replace", **how)
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        for line in self.proc.stderr:
            self.said = [*self.said[-7:], line.strip()]
            got = LINK.search(line)
            if got and not self.link:
                self.link = got.group(0)
                self.ready.set()
        self.ready.set()

    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self):
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(8)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# ================================================================ the window
def _state(port: int):
    """What the SuluCut on this computer is doing: None (not running), "" (private), or the link it is open on."""
    try:
        return httpx.get(f"http://127.0.0.1:{port}/api/public", timeout=4).json().get("online", "")
    except (httpx.HTTPError, ValueError):
        return None


def _wait_state(port: int, want: str, seconds: int) -> bool:
    until = time.time() + seconds
    while time.time() < until:
        if _state(port) == want:
            return True
        time.sleep(1)
    return False


def _beat(link: str, n: int):
    tmp = FILE.with_suffix(".new")
    try:
        tmp.write_text(json.dumps({"link": link, "beat": n}), encoding="utf-8")
        os.replace(tmp, FILE)
    except OSError:
        pass                                                        # being read at this very moment: the next beat gets through


def _awake(on: bool):
    """Windows does not put the computer to sleep by itself while the link is open."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))


def _ask_owner():
    from . import auth
    print("\n  Choose how YOU sign in from other devices.")
    while True:
        email = input("  Your email: ").strip()
        print("  (Nothing shows while you type the password. That is normal.)")
        a = getpass.getpass("  New password, at least 10 characters: ")
        if a != getpass.getpass("  The same password again: "):
            print("  Those two were different. Once more.\n")
            continue
        try:
            set_owner(email, a)
            return print("  Saved.\n")
        except auth.AuthError as e:
            print(f"  {e}\n")


def go_online(port: int = 0, hold=None) -> int:
    from . import launch
    port = port or config.PORT
    if (_state(port) or "") != "":
        print("\n  SuluCut is already online in another window.")
        return 1
    if not owner().password_hash:
        _ask_owner()
    print("\n  Going online...")
    FILE.unlink(missing_ok=True)
    exe, tunnel, n, shown, since = program(), None, 0, "", time.time()
    _awake(True)
    try:
        while True:
            if not tunnel or not tunnel.alive():
                if tunnel:
                    print("\n  The link was lost. Getting a new one...")
                    time.sleep(5)
                tunnel = Tunnel(exe, port)
                tunnel.ready.wait(60)
                if not tunnel.link:
                    print("\n  Cloudflare didn't give a link. Check the internet connection and try again in a few minutes.")
                    print("  What it said: " + (tunnel.said[-1][:300] if tunnel.said else "nothing"))
                    return 1
                since = time.time()
                if _state(port) is None:
                    _beat(tunnel.link, n)
                    launch._start(port)
            n += 1
            _beat(tunnel.link, n)
            if shown != tunnel.link and _state(port) == tunnel.link:
                shown = tunnel.link
                _show(shown)
            elif shown != tunnel.link and time.time() - since > 180:
                print("\n  SuluCut itself didn't answer. Press Update now in SuluCut first, then try this again.")
                return 1
            if hold and hold(shown):
                return 0
            time.sleep(BEAT)
    except KeyboardInterrupt:
        return 0
    finally:
        print("\n  Closing the link...")
        if tunnel:
            tunnel.close()
        FILE.unlink(missing_ok=True)
        _awake(False)
        print("  SuluCut is private again." if _wait_state(port, "", 60) else "  The link is closed.")


def _show(link: str):
    copied = False
    if os.name == "nt":
        try:
            copied = subprocess.run(["clip"], input=link, text=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    print("\n  ============================================================")
    print("   SuluCut is ONLINE. Open this on any phone or computer:\n")
    print(f"   {link}\n")
    print("   " + ("The link is copied. " if copied else "") + "Give it half a minute the first time.")
    print("   Sign in with your email and password.")
    print("   Keep this window open, and this PC on.")
    print("   To go offline: press Ctrl+C, or close this window.")
    print("  ============================================================")


def _server() -> bool:
    """Running on a server that is always online (your Google Cloud SuluCut): only the people part of the menu."""
    return config.env("SULUCUT_PRIVATE") == "1" and not config.ONLINE


def _menu() -> int:
    from . import auth
    while True:
        print("\n  SuluCut " + ("people" if _server() else "online") + "\n\n" + ("" if _server() else "   1  Go online\n")
              + "   2  Add a friend\n   3  Remove a friend\n   4  Change my email or password\n   5  Close")
        pick = input("\n  Type a number and press Enter: ").strip()
        try:
            if pick == "1" and not _server():
                go_online()
            elif pick == "2":
                email = input("  Friend's email: ").strip()
                name = input("  Friend's name: ").strip()
                password = add_friend(email, name)
                print(f"\n  Added. Send your friend these, with the link:\n\n     Email:     {email.lower()}\n     Password:  {password}\n"
                      "\n  They see only their own videos, but use " + ("this server" if _server() else "this PC") + " and your AI key.")
            elif pick == "3":
                here = [f for f in friends() if not f.disabled]
                if not here:
                    print("\n  No friends added yet.")
                    continue
                for i, f in enumerate(here, 1):
                    print(f"   {i}  {f.name or ''}  {f.email}")
                who = input("  Which number? (Enter: nobody) ").strip()
                if who.isdigit() and 1 <= int(who) <= len(here):
                    remove_friend(here[int(who) - 1].id)
                    print("  Removed. They are signed out within a minute.")
            elif pick == "4":
                _ask_owner()
            elif pick == "5":
                return 0
        except (auth.AuthError, RuntimeError, httpx.HTTPError, OSError) as e:
            print(f"\n  {e}")


def main(argv=None) -> int:
    db.init()
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["owner"]:            # the first sign-in of a new server: python -m studio.online owner
            _ask_owner()
            return 0
        return _menu()
    except (KeyboardInterrupt, EOFError):
        return 0


if __name__ == "__main__":
    sys.exit(main())

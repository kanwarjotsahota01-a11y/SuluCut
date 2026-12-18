"""A private SuluCut (SULUCUT_PRIVATE=1, as on your own Google Cloud server from deploy/google-cloud.sh): sign-in is
on, sign-up is closed, the owner sets their email and password from the server, and only the friends they add get in."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-priv-")
os.environ.update(SULUCUT_ACCOUNTS="1", SULUCUT_PRIVATE="1", SULUCUT_ONLINE="", DATABASE_URL="", SULUCUT_UPDATE_CHECK="1", SULUCUT_UPDATE_REPO="someone/SuluCut",
                  SULUCUT_PUBLIC_URL="http://127.0.0.1:8765", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="", SULUCUT_SELF_UPDATING="1")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from studio import config, db, online, server, updates
db.init()
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

check("private: sign-in is on and sign-up closed", (config.ACCOUNTS, config.PRIVATE, config.ONLINE), (True, True, ""))
c = TestClient(server.app)
check("the sign-in page is told there is no sign-up", c.get("/api/public").json()["signup"], False)
r = c.post("/api/auth/signup", json={"email": "stranger@example.com", "password": "a-long-password-123", "name": "S"})
check("a stranger can't sign up", (r.status_code >= 400, "private" in r.text.lower()), (True, True))
check("the home page leads to sign-in, nothing to advertise", c.get("/", follow_redirects=False).headers.get("location"), "/login")
check("on a server the menu is only about people (nothing to go online with)", online._server(), True)

online.set_owner("me@example.com", "my-own-password-42")
r = c.post("/api/auth/login", json={"email": "me@example.com", "password": "my-own-password-42"})
check("the owner signs in with what they chose on the server", r.status_code, 200)
check("...and is the admin (AI settings open)", c.get("/api/ai").status_code, 200)
pw = online.add_friend("friend@example.com", "Friend")
f = TestClient(server.app)
check("a friend the owner added signs in", f.post("/api/auth/login", json={"email": "friend@example.com", "password": pw}).status_code, 200)
check("...but isn't an admin", f.get("/api/ai").status_code, 404)
os.environ.update(SULUCUT_OWNER_EMAIL="Boss@Example.com", SULUCUT_OWNER_PASSWORD="from-railway-settings-1")
check("Railway: the sign-in set in its Variables becomes the owner's", online.owner_from_settings(), "set")
check("...and isn't set again at the next start", online.owner_from_settings(), "same")
check("...and signs in", TestClient(server.app).post("/api/auth/login", json={"email": "boss@example.com", "password": "from-railway-settings-1"}).status_code, 200)
os.environ["SULUCUT_OWNER_PASSWORD"] = "short"
check("a password that is too short is refused, and says why", online.owner_from_settings(), lambda x: x.startswith("error") and "10" in x)
for k in ("SULUCUT_OWNER_EMAIL", "SULUCUT_OWNER_PASSWORD"):
    os.environ.pop(k)
check("nothing set: nothing changes", online.owner_from_settings(), "")
real = updates.Path
updates.Path = lambda p: type("P", (), {"exists": lambda self: str(p) == "/.dockerenv"})()   # as inside Docker
check("on the Google Cloud server, the update page says it updates itself", updates.can_install(),
      lambda x: x[0] is False and "every 30 minutes" in x[1])
updates.Path = real

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)

"""Two people only: with SULUCUT_MAX_MEMBERS=1 a private SuluCut is the owner plus one invited member. The owner
invites from the admin page (a password shown once), a second invitation is refused while the place is taken,
disabling the member frees the place, and re-enabling them is refused while someone else has it. Members never
see each other's videos or the admin pages, and nobody can sign up."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-members-")
os.environ.update(SULUCUT_ACCOUNTS="1", SULUCUT_PRIVATE="1", SULUCUT_MAX_MEMBERS="1", SULUCUT_ONLINE="", DATABASE_URL="",
                  SULUCUT_UPDATE_CHECK="0", SULUCUT_PUBLIC_URL="http://127.0.0.1:8765", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient  # noqa: E402
from studio import config, db, online, server  # noqa: E402
db.init()
SAME = {"Origin": "http://127.0.0.1:8765"}      # the page itself (cross-site requests are refused)
fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


check("a two-person studio: private, one member besides the owner", (config.PRIVATE, config.MAX_MEMBERS), (True, 1))
online.set_owner("owner@example.com", "owner-password-123")
o = TestClient(server.app, headers=SAME)
check("the owner signs in", o.post("/api/auth/login", json={"email": "owner@example.com", "password": "owner-password-123"}).status_code, 200)
r = o.get("/api/admin/members").json()
check("the owner sees one free place", (r["max"], r["free"], r["members"]), (1, 1, []))
r = o.post("/api/admin/members", json={"email": "Friend@Example.com", "name": "Friend"})
check("the owner invites a member and gets their password once", (r.status_code, len(r.json().get("password", "")) >= 16), (200, True))
pw = r.json()["password"]
m = TestClient(server.app, headers=SAME)
check("the member signs in with it", m.post("/api/auth/login", json={"email": "friend@example.com", "password": pw}).status_code, 200)
check("...but can't see the members list or invite anyone", (m.get("/api/admin/members").status_code, m.post("/api/admin/members", json={"email": "x@example.com"}).status_code), (404, 404))
r = o.post("/api/admin/members", json={"email": "third@example.com"})
check("a second member is refused while the place is taken, saying why", (r.status_code, "every place is taken" in r.text), (400, True))
s = TestClient(server.app, headers=SAME).post("/api/auth/signup", json={"email": "stranger@example.com", "password": "a-long-password-123", "name": "S"})
check("nobody can sign up", s.status_code >= 400)
check("a stranger signed out can't reach the videos", TestClient(server.app, headers=SAME).get("/api/jobs").status_code in (401, 403, 404))
check("the member's own video list is their own (empty)", m.get("/api/jobs").json(), [])
fid = o.get("/api/admin/members").json()["members"][0]["id"]
check("the owner disables the member: they are signed out at once", (o.post(f"/api/admin/users/{fid}/disabled", json={"disabled": True}).status_code,
                                                                       m.get("/api/jobs").status_code in (401, 403)), (200, True))
check("...and the place is free again", o.get("/api/admin/members").json()["free"], 1)
check("...for someone else", o.post("/api/admin/members", json={"email": "third@example.com"}).status_code, 200)
r = o.post(f"/api/admin/users/{fid}/disabled", json={"disabled": False})
check("re-enabling the first member is refused while the place is taken", (r.status_code, "every place is taken" in r.text), (400, True))
try:
    online.add_friend("friend@example.com")
    check("...also from the server's own menu", False)
except Exception as e:  # noqa: BLE001
    check("...also from the server's own menu", "every place is taken" in str(e))
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)

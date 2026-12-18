"""Up to 3 AI keys: they take turns, one per request; a key that hits its limit (429) rests and the same question
goes out again with another key; key 2 and 3 are kept, replaced or removed on their own. Nothing goes on the internet."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-keys-"); os.environ["DATABASE_URL"] = ""
os.environ.pop("SULUCUT_AI_KEY", None)
sys.path.insert(0, ".")
from studio import ai   # noqa: E402
fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)


K1, K2, K3 = "AIzaKEY-one-1111111111", "AIzaKEY-two-2222222222", "AIzaKEY-three-33333333"
ai.save("gemini", "gemini-test", "", K1)
check("one key: it is the only one", ai.keys() == [K1] and ai.public()["key_count"] == 1)
ai.save("gemini", "gemini-test", "", None, [K2, K3])
check("key 2 and 3 added, key 1 kept", ai.keys() == [K1, K2, K3])
p = ai.public()
check("the page sees how many, and each one's last characters, never a key", p["key_count"] == 3 and p["key_hints"] == ["1111", "2222", "3333"]
      and K1 not in str(p) and K2 not in str(p) and K3 not in str(p))


class R:
    def __init__(self, code, text="", headers=None):
        self.status_code, self.text, self.headers = code, text, headers or {}

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": '["ok"]'}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1}}


used = []
limited = set()


def post(url, json=None, headers=None, timeout=None):
    k = headers.get("x-goog-api-key")
    used.append(k)
    if k in limited:
        return R(429, f'{{"error": "quota for {k} exceeded", "retryDelay": "40s"}}')
    return R(200)


ai.httpx.post = post
schema = {"type": "ARRAY", "items": {"type": "STRING"}}
for _ in range(6):
    ai.call("gemini-test", "hi", schema)
check("every request uses the next key in turn", used == [K1, K2, K3, K1, K2, K3])

used.clear(); limited.add(K2)
out = [ai.call("gemini-test", "hi", schema)[0] for _ in range(4)]
check("a key at its limit: the question goes out again with another key, and is answered", all(o == ["ok"] for o in out))
check("…and that key rests: it isn't used again for a while", used.count(K2) == 1 and used[-1] != K2 and K3 in used)

try:
    ai.call("gemini-test", "x" * 10 + K1, schema)
except Exception:
    pass
check("errors never show a key", ai.hide(f"bad {K1} and {K3}") == "bad <key> and <key>")

limited.update({K1, K3}); used.clear()
try:
    ai.call("gemini-test", "hi", schema)
    every_limited = False
except ai.AIError as e:
    every_limited = str(e).startswith("HTTP 429")
check("all keys at their limit: the limit is reported (no endless loop)", every_limited and len(used) <= 3)
limited.clear(); ai._resting.clear()

ai.save("gemini", "gemini-test", "", None, [None, ""])
check("key 3 removed on its own; key 1 and 2 stay", ai.keys() == [K1, K2])
ai.save("gemini", "gemini-test", "", None, [K3, None])
check("key 2 replaced on its own", ai.keys() == [K1, K3])
ai.save("gemini", "gemini-test", "", f"{K1}, {K2}, {K3}")
check("three keys pasted in one box, split by commas", ai.keys() == [K1, K2, K3])
ai.save("gemini", "gemini-test", "", K1, ["", ""])
used.clear()
for _ in range(3):
    ai.call("gemini-test", "hi", schema)
check("one key again: every request uses it", used == [K1, K1, K1])
ai.save("openai", "gpt-test", "", "sk-other-key-0000000000")
check("another service starts with only its own key", ai.keys() == ["sk-other-key-0000000000"])
os.environ["SULUCUT_AI_KEY"] = "a"   # (.env is only read when nothing was saved from the page)
print(f"\n{len(fails)} FAILED" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)

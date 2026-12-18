"""TikTok live: a TikTok channel can be added to a streamer, its live page is what gets recorded, and its links are
accepted everywhere links are checked. Nothing here goes on the internet."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-tiktok-"); os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
from studio import creators, live, media, profiles   # noqa: E402
fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)


check("TikTok is one of the streamer platforms", "tiktok" in creators.PLATFORMS)
check("a TikTok link is a TikTok channel", creators.platform_key("https://www.tiktok.com/@jiaplays") == "tiktok")
check("…without www too", creators.platform_key("tiktok.com/@jiaplays") == "tiktok")
check("a look-alike site is not TikTok", creators.platform_key("https://nottiktok.com/@x") == "")
check("its live page is cut back to the channel", creators.channel_link("https://www.tiktok.com/@jia.plays/live") == "https://www.tiktok.com/@jia.plays")
check("the phone site's link too", creators.channel_link("https://m.tiktok.com/@jiaplays") == "https://www.tiktok.com/@jiaplays")
check("a TikTok video stays a video", creators.channel_link("https://www.tiktok.com/@x/video/7312345678901234567") == "https://www.tiktok.com/@x/video/7312345678901234567")
check("recording a TikTok channel opens its live page", live.normalize("https://www.tiktok.com/@jiaplays") == "https://www.tiktok.com/@jiaplays/live")
check("…also when the live page was pasted", live.normalize("tiktok.com/@jiaplays/live") == "https://www.tiktok.com/@jiaplays/live")
check("TikTok links are accepted", media.site_allowed("https://www.tiktok.com/@jiaplays/live"))
check("Twitch is unchanged", live.normalize("https://www.twitch.tv/jynxzi") == "https://www.twitch.tv/jynxzi")
check("YouTube is unchanged", live.normalize("https://www.youtube.com/@jiaplays") == "https://www.youtube.com/@jiaplays/live")
check("the profile reader knows TikTok", profiles.platform_of("https://www.tiktok.com/@jiaplays") == "TikTok")

# A streamer with a TikTok channel keeps it, and records from it when it is their only one
c = creators._fix({"channels": {"tiktok": "https://www.tiktok.com/@jiaplays/live"}})
check("a streamer keeps their TikTok channel", c["channels"].get("tiktok") == "https://www.tiktok.com/@jiaplays")
check("…and records from it when it is the only one", c["channel"] == "https://www.tiktok.com/@jiaplays")

# TikTok's pictures come from numbered servers; anywhere else is still refused
profiles._get = lambda url, accept="", limit=0: ("image/jpeg", b"x")
check("a TikTok picture server is accepted", profiles._picture("https://p16-sign-va.tiktokcdn.com/a.jpeg") == (b"x", "image/jpeg"))
check("another server is not", profiles._picture("https://evil.example.com/a.jpeg") is None)
check("a look-alike is not", profiles._picture("https://p16.tiktokcdn.com.evil.com/a.jpeg") is None)


# The profile: from TikTok's page data, or just the @name when TikTok won't show the page
def page(url, accept="text/html", limit=0):
    data = '{"__DEFAULT_SCOPE__":{"webapp.user-detail":{"userInfo":{"user":{"nickname":"Jia Plays","avatarMedium":"https://p16-sign-va.tiktokcdn.com/a.jpeg"},"stats":{"followerCount":12345}}}}}'
    return "text/html", f'<html><script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">{data}</script></html>'.encode()


profiles._get = page
p = profiles._tiktok_profile("https://www.tiktok.com/@jiaplays")
check("name and followers from the page", p["name"] == "Jia Plays" and p["followers"] == "12.3K followers")
check("its picture", p["pic_url"].startswith("https://p16-sign-va.tiktokcdn.com/"))


def refused(url, accept="", limit=0):
    raise OSError("403")


profiles._get = refused
p = profiles._tiktok_profile("https://www.tiktok.com/@jiaplays")
check("TikTok refusing the page still gives the @name", p["name"] == "@jiaplays" and p["followers"] == "")

# Is it live? yt-dlp answers; "not currently live" is offline, never an error
off = {"live": False, "viewers": None, "title": "", "started": None, "embed": ""}
profiles._ydl_info = lambda url: {"is_live": True, "formats": [{"url": "u"}], "title": "GTA 6 day 14 2026-12-18 09:18", "concurrent_view_count": 88}
lv = profiles.live_now("TikTok", "https://www.tiktok.com/@jiaplays")
check("live on TikTok, with its title and viewers", lv["live"] and lv["title"] == "GTA 6 day 14" and lv["viewers"] == 88)


def offline(url):
    raise RuntimeError("The channel is not currently live")


profiles._ydl_info = offline
check("not live on TikTok is offline", profiles.live_now("TikTok", "https://www.tiktok.com/@jiaplays") == off)

# The recorder asks yt-dlp for an H.264 stream on TikTok, and for the usual one elsewhere
seen = {}


class FakeYDL:
    def __init__(self, opts): seen["format"] = opts.get("format")
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=False):
        return {"is_live": True, "url": "https://pull-flv.tiktokcdn.com/stage/stream.flv", "title": "GTA 6 day 14 2026-12-18 09:18",
                "id": "1", "uploader": "jiaplays"}


import yt_dlp   # noqa: E402
yt_dlp.YoutubeDL = FakeYDL
media._yt = lambda url, work: work({})
got = live.resolve("https://www.tiktok.com/@jiaplays/live")
check("TikTok: the H.264 stream is asked for", "vcodec^=h264" in (seen["format"] or ""))
check("…and its address is handed to the recorder", got["urls"] == ["https://pull-flv.tiktokcdn.com/stage/stream.flv"])
check("…with its title as TikTok shows it (no date added)", got["title"] == "GTA 6 day 14")
live.resolve("https://www.twitch.tv/jynxzi")
check("Twitch asks for the usual stream", seen["format"] == "b[height<=720]/bv*[height<=720]+ba/b")
print(f"\n{len(fails)} FAILED" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)

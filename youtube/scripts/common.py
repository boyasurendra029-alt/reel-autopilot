"""Shared helpers: settings, brain, Gemini (free), free photos, YouTube API, Telegram."""
import json, math, os, re, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent      # the youtube/ folder
REPO = ROOT.parent                                  # the whole GitHub repo
POSTS = ROOT / "posts"
BRAIN_FILE = ROOT / "brain" / "brain.json"
EMB_FILE = ROOT / "brain" / "topic_vectors.json"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
IST = timezone(timedelta(hours=5, minutes=30))


def now():
    return datetime.now(IST)


# ------------------------------------------------------------ brain file
def load_brain():
    if BRAIN_FILE.exists():
        return json.loads(BRAIN_FILE.read_text(encoding="utf-8"))
    return {"posts": [], "playbook": [], "baseline": {}, "last_report": ""}


def save_brain(b):
    BRAIN_FILE.parent.mkdir(exist_ok=True)
    BRAIN_FILE.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------ Gemini (free tier)
_MODELS = None


def text_models():
    """Your chosen models first, then any other free 'flash' model Google currently offers."""
    global _MODELS
    if _MODELS is not None:
        return _MODELS
    models = list(CFG["ai"]["text_models"])
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params={"key": os.environ["GEMINI_API_KEY"], "pageSize": 200}, timeout=60)
        for m in r.json().get("models", []):
            name = m["name"].replace("models/", "")
            bad = ("image", "tts", "audio", "live", "embedding", "vision", "exp", "preview")
            if ("flash" in name and "generateContent" in m.get("supportedGenerationMethods", [])
                    and not any(x in name for x in bad) and name not in models):
                models.append(name)
    except Exception as e:
        print("  could not list Gemini models:", e)
    _MODELS = models
    return models


def gemini(prompt, want_json=True, temperature=0.9, images=None):
    """Patient Gemini call: tries every model, waits and retries for ~10 min when Google is busy."""
    key = os.environ["GEMINI_API_KEY"]
    cfg = {"temperature": temperature}
    if want_json:
        cfg["responseMimeType"] = "application/json"
    parts = [{"text": prompt}] + [{"inlineData": {"mimeType": "image/jpeg", "data": b}} for b in (images or [])]
    body = {"contents": [{"parts": parts}], "generationConfig": cfg}
    models, last = text_models(), None
    for rnd, wait in enumerate([20, 60, 120, 240, 0]):
        for model in list(models):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": key}, json=body, timeout=180)
            except Exception as e:
                last = f"{model}: {e}"
                continue
            if r.status_code == 200:
                try:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(txt) if want_json else txt
                except Exception as e:  # blocked / malformed answer -> try next
                    last = f"{model}: bad answer {e}"
                    continue
            last = f"{model}: {r.status_code} {r.text[:200]}"
            if r.status_code in (400, 404):
                models.remove(model)  # model not available any more
            print("  gemini busy/failed ->", last[:160])
        if not models:
            break
        if wait:
            print(f"  Google AI busy, waiting {wait}s then trying again (round {rnd + 2}/5)...")
            time.sleep(wait)
    raise RuntimeError("Gemini failed after ~10 min of retries: " + str(last))


def embed(texts):
    """Meaning-vectors for topics (used to block repeated ideas). Returns list or None."""
    try:
        model = CFG["ai"]["embed_model"]
        reqs = [{"model": f"models/{model}", "content": {"parts": [{"text": t}]},
                 "outputDimensionality": 256} for t in texts]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
            params={"key": os.environ["GEMINI_API_KEY"]}, json={"requests": reqs}, timeout=120)
        r.raise_for_status()
        return [e["values"] for e in r.json()["embeddings"]]
    except Exception as e:
        print("  embedding unavailable, using word check instead:", e)
        return None


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb + 1e-9)


SEARCH_DOWN = False


def gemini_search(prompt):
    """Gemini + Google Search (free grounding): for news and fact-checking. Returns parsed JSON or None.
    Fast: max ~1 minute. If Google Search is not available today, it says so once and is skipped for this run."""
    global SEARCH_DOWN
    if SEARCH_DOWN:
        return None
    key = os.environ["GEMINI_API_KEY"]
    body = {"contents": [{"parts": [{"text": prompt + "\nAnswer ONLY with the JSON, no other text."}]}],
            "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0.2}}
    t0 = time.time()
    for model in text_models()[:2]:
        for wait in (0, 15):
            if time.time() - t0 > 75:
                break
            time.sleep(wait)
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": key}, json=body, timeout=90)
                if r.status_code != 200:
                    print("  search-gemini busy/failed:", r.status_code, r.text[:120])
                    if r.status_code in (400, 403, 404):
                        break
                    continue
                txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
                m = re.search(r"\{.*\}", txt, re.S)
                if m:
                    return json.loads(m.group(0))
            except Exception as e:
                print("  search-gemini problem:", str(e)[:120])
    SEARCH_DOWN = True
    print("  Google Search (Gemini) not available right now -> skipping search for this run")
    return None


# ------------------------------------------------------------ YouTube official API (free)
def yt_oauth():
    """Full channel login (optional): gives watch %, shares and exact subscribers per Short."""
    return all(os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def yt_key():
    return os.environ.get("YT_API_KEY", "").strip()


def yt_ready():
    """Brain can read YouTube numbers: a free API key is enough (public views / likes / comments / subscribers)."""
    return bool(yt_key()) or yt_oauth()


_TOKEN = None


def yt_token():
    global _TOKEN
    if _TOKEN:
        return _TOKEN
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"YouTube login failed ({r.status_code}): {r.text[:200]}. Make a new YT_REFRESH_TOKEN.")
    _TOKEN = r.json()["access_token"]
    return _TOKEN


def yt(method, url, **kw):
    """YouTube Data API. Uses the API key for public data (free), or the channel login when connected."""
    if not url.startswith("http"):
        url = "https://www.googleapis.com/youtube/v3/" + url
    for attempt in range(3):
        headers, params = dict(kw.pop("headers", {})), dict(kw.pop("params", {}) or {})
        if yt_oauth() and "key" not in params:
            headers["Authorization"] = f"Bearer {yt_token()}"
        elif yt_key():
            params["key"] = yt_key()
        r = requests.request(method, url, headers=headers, params=params, timeout=300, **kw)
        if r.ok:
            return r
        if r.status_code >= 500:
            time.sleep(10)
            continue
        raise RuntimeError(f"YouTube API: {r.status_code} {r.text[:400]}")
    raise RuntimeError("YouTube API: server error")


def channel_info(handle):
    """(uploads playlist id, subscriber count) of any public channel handle."""
    h = "@" + str(handle).lstrip("@")
    it = yt("GET", "channels", params={"part": "contentDetails,statistics", "forHandle": h}).json().get("items", [])
    if not it:
        raise RuntimeError(f"YouTube channel {h} not found")
    return it[0]["contentDetails"]["relatedPlaylists"]["uploads"], int(it[0]["statistics"].get("subscriberCount", 0))


_CHAN_IDS = {}
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "en"}


def resolve_channel_id(handle):
    """Public channel handle -> channel id (no key, reads the public channel page)."""
    h = str(handle).lstrip("@")
    if h in _CHAN_IDS:
        return _CHAN_IDS[h]
    if re.fullmatch(r"UC[\w-]{22}", h):
        return h
    r = requests.get(f"https://www.youtube.com/@{h}", headers=UA, timeout=30, cookies={"CONSENT": "YES+1"})
    m = re.search(r'"channelId":"(UC[\w-]{22})"', r.text) or re.search(r'channel_id=(UC[\w-]{22})', r.text) \
        or re.search(r'youtube\.com/channel/(UC[\w-]{22})', r.text)
    if not m:
        raise RuntimeError(f"YouTube channel @{h} not found")
    _CHAN_IDS[h] = m.group(1)
    return m.group(1)


def is_short(vid):
    """A Short answers 200 on /shorts/ID; normal videos redirect."""
    try:
        r = requests.head(f"https://www.youtube.com/shorts/{vid}", headers=UA, timeout=20, allow_redirects=False,
                          cookies={"CONSENT": "YES+1"})
        return r.status_code == 200
    except Exception:
        return False


def rss_videos(handle, limit=15):
    """FREE, NO KEY: the public YouTube feed of a channel gives latest 15 videos with views + likes."""
    import xml.etree.ElementTree as ET
    cid = resolve_channel_id(handle)
    r = requests.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": cid}, headers=UA, timeout=30)
    if not r.ok:
        raise RuntimeError(f"YouTube feed error {r.status_code}")
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "m": "http://search.yahoo.com/mrss/"}
    out = []
    for e in ET.fromstring(r.content).findall("a:entry", ns)[:limit]:
        vid = e.findtext("yt:videoId", namespaces=ns)
        st = e.find("m:group/m:community/m:statistics", ns)
        rt = e.find("m:group/m:community/m:starRating", ns)
        out.append({"id": vid, "title": e.findtext("a:title", namespaces=ns) or "", "at": e.findtext("a:published", namespaces=ns),
                    "views": int(st.get("views", 0)) if st is not None else 0,
                    "likes": int(rt.get("count", 0)) if rt is not None else 0, "comments": 0,
                    "secs": 30 if is_short(vid) else 600, "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"})
    return out


def pull_videos(handle, limit=15):
    """Latest videos of a public channel with numbers. Uses the API key if you have one, otherwise the free public feed."""
    if not yt_ready():
        return rss_videos(handle, limit), 0
    pl, subs = channel_info(handle)
    res = yt("GET", "playlistItems", params={"part": "snippet", "playlistId": pl, "maxResults": min(limit, 50)}).json()
    ids = [i["snippet"]["resourceId"]["videoId"] for i in res.get("items", [])]
    out = []
    for k in range(0, len(ids), 50):
        vs = yt("GET", "videos", params={"part": "statistics,contentDetails,snippet", "id": ",".join(ids[k:k + 50])}).json()
        for v in vs.get("items", []):
            st, d = v["statistics"], v["contentDetails"].get("duration", "PT0S")
            m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d)
            secs = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0
            th = v["snippet"].get("thumbnails", {})
            out.append({"id": v["id"], "title": v["snippet"]["title"], "at": v["snippet"]["publishedAt"],
                        "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                        "comments": int(st.get("commentCount", 0)), "secs": secs,
                        "thumb": (th.get("high") or th.get("medium") or th.get("default") or {}).get("url")})
    return out, subs


# ------------------------------------------------------------ Telegram (optional, free)
def telegram(text, photo=None, video=None):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return False
    try:
        if video:
            with open(video, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{tok}/sendVideo",
                                  data={"chat_id": chat, "caption": text[:1000], "supports_streaming": "true"},
                                  files={"video": f}, timeout=180)
        elif photo:
            with open(photo, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{tok}/sendPhoto",
                                  data={"chat_id": chat, "caption": text[:1000]}, files={"photo": f}, timeout=60)
        else:
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              data={"chat_id": chat, "text": text[:4000]}, timeout=60)
        r.raise_for_status()
        return True
    except Exception as e:
        print("  telegram failed:", e)
        return False


def telegram_album(paths, caption=""):
    """Send up to 10 photos as one album (Telegram mode)."""
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return False
    try:
        media, files = [], {}
        for i, p in enumerate(paths[:10]):
            item = {"type": "photo", "media": f"attach://p{i}"}
            if i == 0 and caption:
                item["caption"] = caption[:1000]
            media.append(item)
            files[f"p{i}"] = open(p, "rb")
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMediaGroup",
                          data={"chat_id": chat, "media": json.dumps(media)}, files=files, timeout=180)
        for f in files.values():
            f.close()
        r.raise_for_status()
        return True
    except Exception as e:
        print("  telegram album failed:", e)
        return False


# ------------------------------------------------------------ Free real photos (Pixabay / Unsplash / Pexels)
def _pixabay(q, key, n, orient="portrait"):
    r = requests.get("https://pixabay.com/api/", params={"key": key, "q": q[:95], "image_type": "photo",
                     "orientation": "horizontal" if orient == "landscape" else "vertical", "safesearch": "true", "per_page": n}, timeout=60)
    r.raise_for_status()
    return [("pb" + str(h["id"]), h["largeImageURL"], h["webformatURL"], None) for h in r.json().get("hits", [])]


def _unsplash(q, key, n, orient="portrait"):
    r = requests.get("https://api.unsplash.com/search/photos", headers={"Authorization": f"Client-ID {key}"},
                     params={"query": q, "orientation": orient, "per_page": n, "content_filter": "high"}, timeout=60)
    r.raise_for_status()
    return [("us" + p["id"], p["urls"]["regular"] + "&w=1080", p["urls"]["small"], p["links"]["download_location"])
            for p in r.json().get("results", [])]


def _pexels(q, key, n, orient="portrait"):
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key},
                     params={"query": q, "orientation": orient, "per_page": n}, timeout=60)
    r.raise_for_status()
    return [("px" + str(p["id"]), p["src"]["large2x"], p["src"]["medium"], None) for p in r.json().get("photos", [])]


SOURCES = [("PIXABAY_API_KEY", _pixabay), ("UNSPLASH_ACCESS_KEY", _unsplash), ("PEXELS_API_KEY", _pexels)]


def photo_keys_ready():
    return any(os.environ.get(k, "").strip() for k, _ in SOURCES)


def find_photos(query, used, k=4, n=20, orient="portrait"):
    """Search free photo sites (whichever keys you added). Returns up to k fresh options:
    [(photo_id, full_url, small_url, ping_url, key)]"""
    import random
    for q in [query, " ".join(query.split()[-3:]), "dark moody man alone"]:
        for env, fn in SOURCES:
            key = os.environ.get(env, "").strip()
            if not key:
                continue
            try:
                fresh = [h for h in fn(q, key, n, orient) if h[0] not in used]
            except Exception as e:
                print(f"  {env.split('_')[0].lower()} problem:", str(e)[:150])
                continue
            if fresh:
                top = fresh[:10]
                random.shuffle(top)
                return [(*h, key) for h in top[:k]]
    return []


def photo_used(option):
    """Unsplash rule: tell them when a photo is used."""
    pid, full, small, ping, key = option
    if ping:
        try:
            requests.get(ping, headers={"Authorization": f"Client-ID {key}"}, timeout=20)
        except Exception:
            pass

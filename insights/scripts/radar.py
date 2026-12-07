"""INSTAGRAM RADAR — free eyes for the reel + carousel brains (no Facebook developer account needed).

Every morning:
 1. YOUR ACCOUNT : reads your latest posts' public numbers (views, likes, comments) with Apify,
                   finds which post is which brain post (caption match), gives the numbers to the brain.
 2. START COUNT  : sales posts (B) -> reads the comments, counts people who wrote the keyword.
 3. COMPETITORS  : every few days reads your competitors' latest posts, finds their VIRAL ones,
                   Gemini studies them (captions + cover images) -> rules + topic ideas for both brains.
 4. REPORT       : Telegram summary.

python insights/scripts/radar.py          -> normal run
python insights/scripts/radar.py --force  -> also scan competitors today
"""
import base64, difflib, json, os, re, statistics, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buffer_api import buffer_ready, post_info  # noqa: E402

HERE = Path(__file__).resolve().parent.parent          # insights/
REPO = HERE.parent
CFG = yaml.safe_load((HERE / "config.yaml").read_text(encoding="utf-8"))
MAIN = yaml.safe_load((REPO / "config.yaml").read_text(encoding="utf-8"))
DATA = HERE / "data"
STATE_FILE = DATA / "state.json"
MARKET_FILE = DATA / "market.json"
IST = timezone(timedelta(hours=5, minutes=30))
API = "https://api.apify.com/v2"
KW = str(MAIN.get("cta_keyword", "START")).upper()
ME = str(CFG.get("my_username") or "").lstrip("@").lower()

BRAINS = {  # which brain learns from which Instagram post type
    "reel": REPO / "brain" / "brain.json",
    "carousel": REPO / "carousel" / "brain" / "brain.json",
}


def now():
    return datetime.now(IST)


def jload(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def jsave(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ================================================================== helpers
def telegram(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print(text)
        return
    for i in range(0, len(text), 3900):
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text[i:i + 3900], "disable_web_page_preview": "true"},
                          timeout=60).raise_for_status()
        except Exception as e:
            print("  telegram failed:", e)


def gemini(prompt, images=None):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    parts = [{"text": prompt}] + [{"inlineData": {"mimeType": "image/jpeg", "data": b}} for b in (images or [])]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"}}
    models = list(MAIN.get("ai", {}).get("text_models") or ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
    for wait in (0, 30, 90):
        time.sleep(wait)
        for m in models:
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                  params={"key": key}, json=body, timeout=180)
                if r.status_code == 200:
                    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                print("  gemini", m, r.status_code, r.text[:120])
            except Exception as e:
                print("  gemini", m, e)
    return None


# ================================================================== APIFY
def token():
    return os.environ.get("APIFY_TOKEN", "").strip()


def apify_usage():
    """(used $, plan limit $) this month, or (None, None)."""
    try:
        r = requests.get(f"{API}/users/me/limits", headers={"Authorization": f"Bearer {token()}"}, timeout=60)
        d = r.json()["data"]
        return float(d["current"]["monthlyUsageUsd"]), float(d["limits"]["maxMonthlyUsageUsd"])
    except Exception as e:
        print("  could not read Apify usage:", e)
        return None, None


def budget_ok(state, need_usd):
    used, limit = apify_usage()
    if used is None:  # fall back to our own estimate
        month = now().strftime("%Y-%m")
        used = state.get("spend", {}).get(month, 0.0)
    cap = float(CFG.get("monthly_budget_usd", 4.5))
    if used + need_usd > cap:
        print(f"  💸 budget stop: used ${used:.2f} of ${cap} this month")
        return False
    return True


def note_spend(state, usd):
    month = now().strftime("%Y-%m")
    state.setdefault("spend", {})[month] = round(state.get("spend", {}).get(month, 0.0) + usd, 4)


def run_actor(actor, payload, max_wait=600):
    """Start an Apify actor, wait for it, return its results (list)."""
    h = {"Authorization": f"Bearer {token()}"}
    r = requests.post(f"{API}/acts/{actor}/runs", headers=h, json=payload, timeout=60)
    r.raise_for_status()
    run = r.json()["data"]
    t0 = time.time()
    while run["status"] in ("READY", "RUNNING") and time.time() - t0 < max_wait:
        time.sleep(10)
        run = requests.get(f"{API}/actor-runs/{run['id']}", headers=h, timeout=60).json()["data"]
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify {actor} ended with status {run['status']}")
    items = requests.get(f"{API}/datasets/{run['defaultDatasetId']}/items", headers=h,
                         params={"clean": "true", "format": "json"}, timeout=120).json()
    return items if isinstance(items, list) else []


def scrape_posts(usernames, limit):
    items = run_actor(CFG["apify"]["posts_actor"], {"username": usernames, "resultsLimit": limit})
    posts = [clean(i) for i in items if not i.get("error")]
    bad = [i for i in items if i.get("error")]
    if bad:
        print("  ⚠️ Apify could not read:", [b.get("inputUrl") or b.get("username") or b.get("error") for b in bad][:5])
    return [p for p in posts if p]


def clean(i):
    """Apify post -> the few numbers the brain needs (works with old + new field names)."""
    code = i.get("shortCode") or i.get("shortcode") or i.get("code")
    if not code:
        return None
    t = str(i.get("type") or "").lower()
    prod = str(i.get("productType") or "").lower()
    kind = ("carousel" if (t == "sidecar" or prod == "carousel_container") else
            "reel" if (t == "video" or prod == "clips") else "image")
    ts = i.get("timestamp") or i.get("takenAt") or i.get("taken_at")
    try:
        when = (datetime.fromtimestamp(ts, IST) if isinstance(ts, (int, float))
                else datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(IST))
    except Exception:
        when = None
    views = i.get("videoPlayCount") or i.get("videoViewCount") or i.get("playCount") or i.get("viewCount") or 0
    lc = i.get("latestComments") or []
    return {
        "code": code, "kind": kind, "owner": str(i.get("ownerUsername") or "").lower(),
        "url": i.get("url") or f"https://www.instagram.com/p/{code}/",
        "caption": i.get("caption") or "", "time": when.isoformat() if when else None,
        "views": int(views or 0), "likes": max(int(i.get("likesCount") or 0), 0),
        "comments": int(i.get("commentsCount") or 0),
        "cover": i.get("displayUrl") or (i.get("images") or [None])[0],
        "slides": [u for u in ([i.get("displayUrl")] + list(i.get("images") or []) +
                               [c.get("displayUrl") for c in (i.get("childPosts") or []) if isinstance(c, dict)]) if u],
        "video_url": i.get("videoUrl"),
        "latest_comments": [{"user": str(c.get("ownerUsername") or "").lower(), "text": c.get("text") or ""}
                            for c in lc if isinstance(c, dict)],
    }


def keyword_people(comments):
    return {c["user"] or c["text"] for c in comments
            if KW in (c.get("text") or "").upper() and c.get("user") != ME}


def scrape_comments(url, limit):
    items = run_actor(CFG["apify"]["comments_actor"], {"directUrls": [url], "resultsLimit": limit})
    return [{"user": str(c.get("ownerUsername") or "").lower(), "text": c.get("text") or ""} for c in items]


# ================================================================== 1. YOUR ACCOUNT -> BRAINS
def norm(s):
    s = re.sub(r"#\S+", " ", (s or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()[:300]


def ptime(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(IST)


def link_posts(brain, mine, kind, used):
    """Brain post <-> real Instagram post, by caption (you post by hand / Buffer, so no media id)."""
    linked = 0
    for p in brain.get("posts", []):
        if p.get("ig_code") or p.get("media_id") or not p.get("published") or not p.get("caption"):
            continue
        made = ptime(p["published_at"])
        best, best_r = None, 0.0
        for m in mine:
            if m["kind"] != kind or m["code"] in used or not m["time"]:
                continue
            t = ptime(m["time"])
            if not (made - timedelta(hours=3) <= t <= made + timedelta(days=5)):
                continue
            r = difflib.SequenceMatcher(None, norm(p["caption"]), norm(m["caption"])).ratio()
            if r > best_r:
                best, best_r = m, r
        if best and best_r >= 0.55:
            p["ig_code"], p["ig_url"], p["published_at"] = best["code"], best["url"], best["time"]
            used.add(best["code"])
            linked += 1
            print(f"  🔗 {kind} {p['id']} = {best['url']} ({best_r:.0%} caption match)")
    return linked


def give_numbers(brain, mine, kind, state):
    by_code = {m["code"]: m for m in mine}
    updated = 0
    for p in brain.get("posts", []):
        m = by_code.get(p.get("ig_code"))
        if not m or p.get("final"):
            continue
        age = (now() - ptime(p["published_at"])).total_seconds() / 3600
        old = p.get("metrics", {})
        kw = keyword_people(m["latest_comments"])
        kw_n = max(len(kw), old.get("keyword_comments", 0))
        # sales posts: read ALL comments once (after ~40h) for an exact START count
        if (p.get("reel") == "B" and m["comments"] > len(m["latest_comments"]) and age >= 40
                and not p.get("kw_checked") and token()):
            n = min(m["comments"] + 10, int(CFG["apify"]["max_comments_per_post"]))
            if budget_ok(state, n * 0.0023):
                try:
                    kw_n = max(kw_n, len(keyword_people(scrape_comments(m["url"], n))))
                    note_spend(state, n * 0.0023)
                    p["kw_checked"] = True
                except Exception as e:
                    print("  comment read failed:", e)
        if old.get("source") == "buffer":  # Buffer already gave the real numbers -> only add START count
            old["keyword_comments"] = kw_n
            updated += 1
            continue
        if kind == "reel":
            reach = m["views"] or m["likes"] * 20
        else:  # carousels: Instagram hides views publicly -> engagement is the size signal
            reach = m["likes"] + m["comments"] * 3
        p["metrics"] = {"reach": reach, "views": m["views"], "likes": m["likes"], "comments": m["comments"],
                        "keyword_comments": kw_n, "source": "public (Apify)"}
        p["age_hours"] = round(age)
        if 18 <= age <= 36 and "reach_24h" not in p:
            p["reach_24h"] = reach
        if age > 24 * 7:
            p["final"] = True
        updated += 1
    return updated


def own_account(state):
    mine = scrape_posts([ME], int(CFG["own_posts_per_run"]))
    note_spend(state, len(mine) * 0.0012)
    mine = [m for m in mine if not m["owner"] or m["owner"] == ME]
    print(f"  📥 read {len(mine)} of your posts")
    used = set()
    summary = {}
    for kind, path in BRAINS.items():
        if not path.exists():
            continue
        brain = jload(path, {"posts": []})
        used |= {p.get("ig_code") for p in brain.get("posts", []) if p.get("ig_code")}
        n_link = link_posts(brain, mine, kind, used)
        n_upd = give_numbers(brain, mine, kind, state)
        jsave(path, brain)
        summary[kind] = (n_link, n_upd)
    jsave(DATA / "my_posts.json", mine)
    return mine, summary


def buffer_numbers():
    """Posts sent through Buffer -> REAL Instagram numbers (reach, saves, shares, watch time). Free."""
    fixed, alerts = 0, []
    for kind, path in BRAINS.items():
        if not path.exists():
            continue
        brain = jload(path, {"posts": []})
        for p in brain.get("posts", []):
            if not p.get("buffer_id") or p.get("final"):
                continue
            try:
                info = post_info(p["buffer_id"])
            except Exception as e:
                print("  Buffer stats failed:", str(e)[:150])
                continue
            if info.get("error") and not p.get("buffer_error"):
                p["buffer_error"] = info["error"].get("message", "error")
                alerts.append(f"⚠️ Buffer could not publish {kind} {p['id']}: {p['buffer_error']}\n"
                              f"Open Buffer app → post it by hand from there.")
            link = info.get("externalLink") or ""
            code = re.search(r"/(?:p|reel|reels)/([^/?#]+)", link)
            if code and not p.get("ig_code"):
                p["ig_code"], p["ig_url"] = code.group(1), link
            if info.get("sentAt"):
                p["published_at"] = ptime(info["sentAt"]).isoformat()
            mt = {m["type"]: m["value"] for m in info.get("metrics") or []}
            if not info.get("metricsUpdatedAt") or not any(mt.values()):
                continue
            old = p.get("metrics", {})
            reach = mt.get("reach") or mt.get("views") or mt.get("impressions") or 0
            p["metrics"] = {"reach": reach, "views": mt.get("views", 0), "likes": mt.get("reactions", mt.get("likes", 0)),
                            "comments": mt.get("comments", 0), "shares": mt.get("shares", 0),
                            "saved": mt.get("saves", 0), "follows": mt.get("follows", 0),
                            "avg_watch_sec": mt.get("averageTimeWatched", 0),
                            "keyword_comments": old.get("keyword_comments", 0), "source": "buffer"}
            age = (now() - ptime(p["published_at"])).total_seconds() / 3600
            p["age_hours"] = round(age)
            if 18 <= age <= 40 and "reach_24h" not in p:
                p["reach_24h"] = reach
            if age > 24 * 8:
                p["final"] = True
            fixed += 1
        jsave(path, brain)
    if alerts:
        telegram("\n\n".join(alerts))
    print(f"  📊 Buffer gave real numbers for {fixed} posts")
    return fixed


# ================================================================== 2. COMPETITORS -> RULES
def size(m):
    return m["views"] if m["kind"] == "reel" and m["views"] else m["likes"] + m["comments"] * 3


def find_viral(posts):
    out = []
    by_owner = {}
    for m in posts:
        by_owner.setdefault((m["owner"], m["kind"] == "reel"), []).append(m)
    for (_, _), group in by_owner.items():
        med = max(statistics.median([size(m) for m in group]), 1)
        for m in group:
            m["power"] = round(size(m) / med, 2)
    posts = sorted(posts, key=lambda m: m["power"], reverse=True)
    out = [m for m in posts if m["power"] >= float(CFG["viral_multiplier"])]
    return (out or posts[:5])[:12]


def cover_b64(url):
    try:
        r = requests.get(url, timeout=30)
        if r.status_code == 200 and len(r.content) < 3_000_000:
            return base64.b64encode(r.content).decode()
    except Exception:
        pass
    return None


def get_bytes(url, limit=25_000_000):
    try:
        r = requests.get(url, timeout=60)
        if r.status_code == 200 and len(r.content) < limit:
            return r.content
    except Exception:
        pass
    return None


def b64(raw):
    return base64.b64encode(raw).decode()


def frames_for(m):
    """Pictures Gemini studies for one viral post: carousel = first 4 slides, reel = 3 video frames (or the cover)."""
    out = []
    if m["kind"] == "reel" and m.get("video_url"):
        raw = get_bytes(m["video_url"])
        if raw:
            import subprocess, tempfile
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "v.mp4").write_bytes(raw)
                for k, t in enumerate(("0.4", "2.0", "4.0")):
                    o = Path(d) / f"f{k}.jpg"
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", t, "-i", str(Path(d) / "v.mp4"),
                                    "-frames:v", "1", "-vf", "scale=540:-2", str(o)], timeout=60)
                    if o.exists() and o.stat().st_size > 1000:
                        out.append(b64(o.read_bytes()))
    if not out:
        for u in (m["slides"][:4] if m["kind"] == "carousel" else [m.get("cover")]):
            raw = get_bytes(u, 3_000_000) if u else None
            if raw:
                out.append(b64(raw))
    return out


# BRAND LOCK: lessons may change words / hook / order of ideas only - never colours, fonts, backgrounds, layout, logo.
LOOK_WORDS = re.compile(r"colou?r|font|typeface|gradient|neon|background|\bbg\b|border|sticker|logo|watermark|filter|"
                        r"overlay|animation|transition|emoji|layout|split.?screen|template|theme|"
                        r"\b(red|yellow|green|blue|pink|purple|orange|white|black|beige)\b|dark mode", re.I)


def brand_safe(text):
    """Keep only advice about words/ideas. Anything about how the post LOOKS is dropped (the system keeps the look fixed)."""
    return bool(text) and not LOOK_WORDS.search(str(text))


REEL_LAYOUTS = ["classic", "statement", "bignum"]
CAROUSEL_LAYOUTS = ["pairs-split", "pairs-band", "list-classic", "list-center", "list-bottom"]


def layout_votes(res, kind):
    """Which of MY templates do the viral competitor posts look like most? -> brain tests those more."""
    valid = REEL_LAYOUTS if kind == "reel" else CAROUSEL_LAYOUTS
    votes = {}
    for b in res.get("blueprints") or []:
        if isinstance(b, dict) and b.get("closest_template") in valid:
            votes[b["closest_template"]] = votes.get(b["closest_template"], 0) + 1
    return sorted(votes, key=votes.get, reverse=True)


def competitors(state, mine):
    try:
        import control
        tg = control.sync()          # also picks up pages you added in Telegram
    except Exception as e:
        print("  control not read:", e)
        tg = {}
    same = [str(c).lstrip("@").lower() for c in list(CFG.get("competitors") or []) + list(tg.get("competitors") or []) if c]
    other = [str(c).lstrip("@").lower() for c in list(CFG.get("formula_pages") or []) + list(tg.get("formula_pages") or []) if c]
    names = same + [o for o in other if o not in same]
    if not names:
        print("  (no competitors in insights/config.yaml yet)")
        return None
    n = int(CFG["competitor_posts_each"])
    if not budget_ok(state, len(names) * n * 0.0012):
        return None
    posts = scrape_posts(names, n)
    note_spend(state, len(posts) * 0.0012)
    print(f"  📥 read {len(posts)} competitor posts")
    if not posts:
        return None
    viral = find_viral(posts)
    my_med = statistics.median([size(m) for m in mine]) if mine else 0
    study, pics, index = viral[:5], [], []
    for n, m in enumerate(study, 1):
        fr = frames_for(m)
        index.append(f"post {n} = images {len(pics) + 1}-{len(pics) + len(fr)} "
                     f"({'carousel slides in order' if m['kind'] == 'carousel' else 'reel frames at 0.4s, 2s, 4s'})" if fr
                     else f"post {n} = no images")
        pics += fr
    show = [{"page": m["owner"], "group": "other_niche" if m["owner"] in other and m["owner"] not in same else "my_niche",
             "type": m["kind"], "times_their_normal": m["power"], "views": m["views"],
             "likes": m["likes"], "comments": m["comments"], "caption": m["caption"][:400]} for m in viral]
    res = gemini(f"""You are a top Instagram growth strategist for Telugu pages.
My page: @{ME}. Audience: {MAIN['page']['audience']}.
My content: Telugu money-mindset / self-growth reels (5-sec text reels) and photo carousels. I NEVER name any skill or course.
These are my competitors' posts that did {CFG['viral_multiplier']}x+ better than their own normal posts:
{json.dumps(show, ensure_ascii=False)}
Attached images belong to the first {len(study)} posts of that list: {"; ".join(index)}.
LOOK at every image like a designer + strategist: layout (split screen / top-bottom / centered / full photo), where the text sits,
text size and contrast, background type, how many words per slide, the hook text, how points are numbered, colour use,
how the last slide closes. Read the hook text. Find WHY these went viral: topic, hook words, emotion, format, cover design, caption trick.
Posts with group "my_niche" teach topics, angles and formulas. Posts with group "other_niche" are from DIFFERENT niches:
never take their topic - extract only the transferable FORMULA (hook structure, first-line pattern, number of points, text length,
pacing, emotion trigger, format, caption pattern, comment bait) and say exactly how to rebuild it for MY Telugu self-growth content.
Think like the world's best Instagram content strategist. Give rules I can copy (adapt, never copy word for word). No rules about naming skills/courses.
MY TEMPLATE LIBRARY (the brain can switch between these; colours/fonts/watermark/character never change):
 reels: classic = title on top, numbered small points, character at the side | statement = very big centered title + centered points, no numbers
        | bignum = big red numbers 1,2,3 beside short points
 carousels: pairs-split = 50/50 two photos, text on each half | pairs-band = same split with a dark text band across each half
        | list-classic = full photo, left-aligned heading + bullets | list-center = same but centered | list-bottom = text anchored at the bottom over a dark fade
For every blueprint pick "closest_template" = the ONE name from this library that is closest to that viral post's layout (reel posts: reel names, carousel posts: carousel names).
If the viral layout is clearly NOT covered, describe it in "missing_layout" (one line), else "none".
Return JSON: {{
 "reel_rules": ["max 5 short rules for my text reels"],
 "carousel_rules": ["max 5 short rules for my carousels, esp. the first slide"],
 "hot_topics": ["6 topic ideas trending in this niche now, one line each"],
 "blueprints": [{{"post": "post number", "layout": "e.g. split screen top/bottom, 2 photos + text", "text_placement": "where + how big",
   "hook_pattern": "how the first line/slide is built", "points": "how many + how written (length, numbering)",
   "structure": "slide-by-slide or second-by-second flow", "why_it_works": "1 sentence psychology", "closest_template": "name from my library", "missing_layout": "none or one line",
   "my_version": "how to rebuild it in MY brand: reels = warm beige background, black text, red keyword; carousels = dark photo background, white text, yellow keyword, @nextversion_telugu watermark; give a concrete Telugu example hook"}}],
 "winning_layout": "the 1-2 layouts that appear most among the viral posts",
 "formulas": ["up to 6 proven formulas, each: 'PATTERN: ... -> FOR ME: concrete example hook/slide idea for Telugu self-growth'"],
 "hooks_seen": ["up to 6 best hooks you saw on the covers, translated to simple English"],
 "summary": "2 sentences in simple English: what is winning in this niche right now"
}}""", images=pics) or {}
    market = {"date": now().strftime("%Y-%m-%d"), "viral": viral, "lessons": res,
              "my_median": my_med, "pages": names}
    jsave(MARKET_FILE, market)
    for kind, path in BRAINS.items():
        if not path.exists():
            continue
        brain = jload(path, {"posts": []})
        rules = res.get("reel_rules" if kind == "reel" else "carousel_rules", [])[:5]
        topics = res.get("hot_topics", [])[:6]
        bp = [f"FORMAT BLUEPRINT (words + structure only): hook={b.get('hook_pattern')}; points={b.get('points')}; "
              f"flow={b.get('structure')}; why={b.get('why_it_works')}; REBUILD: {b.get('my_version') if brand_safe(b.get('my_version')) else 'write your own Telugu version'}"
              for b in (res.get("blueprints") or [])[:4] if isinstance(b, dict)]
        brain["market_rules"] = [r for r in (bp + [f"PROVEN FORMULA (apply to my content): {x}" for x in res.get("formulas", [])[:6]] +
                                 [f"COMPETITOR LESSON: {r}" for r in rules] +
                                 [f"HOT TOPIC idea (adapt in your own way): {t}" for t in topics])
                                 if brand_safe(re.sub(r"^[A-Z ()\-+]+[:]", "", r, count=1).split("REBUILD:")[0])]
        brain["market_date"] = market["date"]
        brain["layout_hint"] = layout_votes(res, kind)
        jsave(path, brain)
    return market


# ================================================================== 3. REPORT
def report(mine, summary, market):
    week = [m for m in mine if m["time"] and now() - ptime(m["time"]) <= timedelta(days=7)]
    lines = [f"📡 INSTAGRAM RADAR {now().strftime('%d %b')}"]
    if week:
        reels = [m for m in week if m["kind"] == "reel"]
        best = max(week, key=size)
        kw = sum(len(keyword_people(m["latest_comments"])) for m in week)
        lines += [f"\n👤 YOU (last 7 days): {len(week)} posts",
                  f"Reel views: {sum(m['views'] for m in reels):,}  |  Likes: {sum(m['likes'] for m in week):,}"
                  f"  |  Comments: {sum(m['comments'] for m in week):,}",
                  f"'{KW}' comments seen: {kw}",
                  f"🔥 Best: {best['url']} ({best['views'] or best['likes']:,} {'views' if best['views'] else 'likes'})"]
    for kind, (a, b) in summary.items():
        if kind == "buffer":
            lines.append(f"📊 Buffer: real numbers (reach, saves, shares) for {a} posts")
        else:
            lines.append(f"🧠 {kind} brain: {a} new posts matched, {b} posts got fresh numbers")
    if market:
        les = market["lessons"]
        lines += [f"\n🕵️ COMPETITORS ({len(market['pages'])} pages) — viral right now:"]
        for m in market["viral"][:5]:
            lines.append(f"• @{m['owner']} {m['power']}x normal — {m['url']}")
        miss = sorted({str(b.get("missing_layout")) for b in (les.get("blueprints") or []) if isinstance(b, dict)
                       and str(b.get("missing_layout") or "none").lower() not in ("none", "")})
        if les.get("winning_layout"):
            lines.append(f"\n🧩 Winning layouts: {les['winning_layout']}")
        if miss:
            lines.append("🆕 Layouts you don't have yet (tell Claude to add one): " + " | ".join(miss[:3]))
        if les.get("summary"):
            lines.append(f"\n💡 {les['summary']}")
        if les.get("winning_layout"):
            lines.append(f"\n🧩 Winning layout: {les['winning_layout']}")
        for b in (les.get("blueprints") or [])[:3]:
            if isinstance(b, dict):
                lines.append(f"\n📐 Post {b.get('post')}: {b.get('layout')}\nHook: {b.get('hook_pattern')}\n"
                             f"Why: {b.get('why_it_works')}\nFor you: {b.get('my_version')}")
        for k, title in (("formulas", "Proven formulas for you"), ("reel_rules", "Reel lessons"), ("carousel_rules", "Carousel lessons"),
                         ("hot_topics", "Hot topics")):
            if les.get(k):
                lines.append(f"\n{title}:\n- " + "\n- ".join(les[k][:5]))
        lines.append("\n(Both brains will use these from the next post.)")
    telegram("\n".join(lines))


def main():
    if not token() and not buffer_ready():
        print("No APIFY_TOKEN or BUFFER_API_KEY secret -> radar off.")
        return
    state = jload(STATE_FILE, {})
    mine, summary, market = [], {}, None
    if buffer_ready():
        print("📊 Reading real stats from Buffer...")
        try:
            summary["buffer"] = (buffer_numbers(), 0)
        except Exception as e:
            print("  Buffer step failed:", e)
    if not token() or not ME:
        jsave(STATE_FILE, state)
        return
    if not budget_ok(state, 0.05):
        telegram("📡 Radar paused: Apify free credit for this month is almost used. Restarts next month.")
        return
    print("📡 Reading your account...")
    mine, summary2 = own_account(state)
    summary.update(summary2)
    last = state.get("last_competitor_scan")
    due = (not last or (now().date() - datetime.fromisoformat(last).date()).days >= int(CFG["competitor_every_days"]))
    if due or "--force" in sys.argv:
        print("🕵️ Reading competitors...")
        try:
            market = competitors(state, mine)
            if market:
                state["last_competitor_scan"] = now().date().isoformat()
        except Exception as e:
            print("  competitor scan failed:", e)
    if market or not state.get("first_report_sent") or now().weekday() == 6:
        report(mine, summary, market)
        state["first_report_sent"] = True
    jsave(STATE_FILE, state)


if __name__ == "__main__":
    main()

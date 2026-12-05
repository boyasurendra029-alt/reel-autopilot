"""THE BRAIN (YouTube Shorts) — SEE · THINK · LEARN · PROTECT · REPORT

SEE      reads every Short's stats from YouTube (also Shorts you uploaded by hand: matched by title)
THINK    5 powers per Short: hook (% watched), reach (views), spread (shares), value (likes), follow (subscribers)
         smart testing (Thompson sampling) of niche, title style, 1-or-2 photos, CTA; newer results count more
LEARN    Gemini compares best vs worst Shorts and writes rules the writer follows
PROTECT  views-drop alarm -> slow mode
REPORT   weekly (Sunday) + monthly (1st) Telegram reports
"""
import difflib, math, random, re, statistics
from datetime import datetime, timedelta, timezone

from common import CFG, gemini, now, telegram, yt, yt_ready

BC = CFG["brain"]
NICHES = list(CFG["niches"])


def parse_time(s):
    s = s.replace("Z", "+00:00")
    if re.search(r"[+-]\d{4}$", s):
        s = s[:-2] + ":" + s[-2:]
    return datetime.fromisoformat(s)


def age_hours(p):
    return (now() - parse_time(p["published_at"])).total_seconds() / 3600


# ================================================================== SEE
def norm(t):
    return re.sub(r"[#\s]+", " ", (t or "").lower().replace("shorts", "")).strip()[:90]


def my_uploads(limit=150):
    ch = yt("GET", "channels", params={"part": "contentDetails", "mine": "true"}).json()["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    out, token = [], None
    while len(out) < limit:
        params = {"part": "snippet", "playlistId": pl, "maxResults": 50}
        if token:
            params["pageToken"] = token
        res = yt("GET", "playlistItems", params=params).json()
        out += [{"id": i["snippet"]["resourceId"]["videoId"], "title": i["snippet"]["title"],
                 "at": i["snippet"]["publishedAt"]} for i in res.get("items", [])]
        token = res.get("nextPageToken")
        if not token:
            break
    return out


def link_manual(brain):
    """Shorts you uploaded by hand (Telegram mode) -> found by title, so the brain learns from them too."""
    waiting = [p for p in brain["posts"] if p.get("manual") and not p.get("video_id")]
    if not waiting:
        return
    vids = my_uploads()
    used = {p.get("video_id") for p in brain["posts"]}
    for p in waiting:
        best, best_r = None, 0.0
        for v in vids:
            if v["id"] in used:
                continue
            r = difflib.SequenceMatcher(None, norm(p["yt_title"]), norm(v["title"])).ratio()
            if r > best_r:
                best, best_r = v, r
        if best and best_r >= 0.7:
            p["video_id"], p["published_at"] = best["id"], parse_time(best["at"]).isoformat()
            used.add(best["id"])
            print(f"  linked hand-uploaded Short {p['id']} -> {best['id']} ({best_r:.0%} title match)")


def fetch_stats(ids):
    """views/likes/comments (live) + watch %, shares, subscribers (YouTube Analytics, 1-2 days late)."""
    out = {i: {} for i in ids}
    for k in range(0, len(ids), 50):
        part = ids[k:k + 50]
        res = yt("GET", "videos", params={"part": "statistics", "id": ",".join(part)}).json()
        for v in res.get("items", []):
            s = v["statistics"]
            out[v["id"]].update(views=int(s.get("viewCount", 0)), likes=int(s.get("likeCount", 0)),
                                comments=int(s.get("commentCount", 0)))
        try:
            rep = yt("GET", "https://youtubeanalytics.googleapis.com/v2/reports", params={
                "ids": "channel==MINE", "startDate": "2020-01-01", "endDate": now().strftime("%Y-%m-%d"),
                "metrics": "views,averageViewPercentage,averageViewDuration,shares,subscribersGained",
                "dimensions": "video", "filters": "video==" + ",".join(part)}).json()
            cols = [c["name"] for c in rep.get("columnHeaders", [])]
            for row in rep.get("rows", []):
                d = dict(zip(cols, row))
                out[d["video"]].update(watch_pct=d.get("averageViewPercentage", 0), shares=d.get("shares", 0),
                                       subs=d.get("subscribersGained", 0),
                                       watch_sec=d.get("averageViewDuration", 0))
        except Exception as e:
            print("  analytics not ready yet:", str(e)[:150])
    for m in out.values():
        m["reach"] = m.get("views", 0)
    return out


def collect(brain):
    if not yt_ready():
        return
    for job in (market_radar, viewer_requests):
        try:
            job(brain)
        except Exception as e:
            print("  skipped:", str(e)[:150])
    try:
        link_manual(brain)
    except Exception as e:
        print("  could not read your uploads:", str(e)[:200])
    todo = [p for p in brain["posts"] if p.get("video_id") and not p.get("final")]
    if not todo:
        return
    try:
        stats = fetch_stats([p["video_id"] for p in todo])
    except Exception as e:
        print("  could not read stats:", str(e)[:200])
        return
    for p in todo:
        m = stats.get(p["video_id"])  # noqa
        if m:
            p["metrics"], p["age_hours"] = m, round(age_hours(p))
            if p["age_hours"] > 24 * 10:
                p["final"] = True


MARKET_Q = {"money_growth": "money telugu", "facts": "facts telugu", "news": "telugu news", "psychology": "psychology telugu"}


def market_radar(brain):
    """Every 3 days: the most viewed Telugu Shorts of the last 7 days in each niche (learn what works NOW)."""
    if not CFG["create"].get("market_radar", True):
        return
    last = brain.get("market_on")
    if last and (now() - parse_time(last)).days < 3:
        return
    market = {}
    since = (now() - timedelta(days=7)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for niche, q in MARKET_Q.items():
        try:
            res = yt("GET", "search", params={"part": "snippet", "type": "video", "videoDuration": "short",
                                              "order": "viewCount", "publishedAfter": since, "regionCode": "IN",
                                              "relevanceLanguage": "te", "q": q + " #shorts", "maxResults": 15}).json()
            ids = [i["id"]["videoId"] for i in res.get("items", [])]
            if not ids:
                continue
            st = yt("GET", "videos", params={"part": "statistics,snippet", "id": ",".join(ids)}).json()
            rows = sorted(((v["snippet"]["title"][:90], int(v["statistics"].get("viewCount", 0)))
                           for v in st.get("items", [])), key=lambda x: -x[1])
            market[niche] = [f"{t} ({v:,})" for t, v in rows[:12]]
        except Exception as e:
            print("  market radar skipped:", str(e)[:150])
            return
    if market:
        brain["market"], brain["market_on"] = market, now().isoformat()
        print("  📡 market radar updated:", {k: len(v) for k, v in market.items()})


def viewer_requests(brain):
    """Read comments on your recent Shorts -> topics viewers ask for ("next video on ...")."""
    if not CFG["create"].get("viewer_requests", True):
        return
    if brain.get("requests_on") == now().strftime("%Y-%m-%d"):
        return
    vids = [p["video_id"] for p in brain["posts"] if p.get("video_id")][-12:]
    texts = []
    for v in vids:
        try:
            res = yt("GET", "commentThreads", params={"part": "snippet", "videoId": v, "maxResults": 40,
                                                      "order": "relevance", "textFormat": "plainText"}).json()
            texts += [i["snippet"]["topLevelComment"]["snippet"]["textDisplay"][:200] for i in res.get("items", [])]
        except Exception:
            pass
    brain["requests_on"] = now().strftime("%Y-%m-%d")
    if len(texts) < 3:
        return
    try:
        res = gemini(f"""These are YouTube comments on a Telugu Shorts channel. List the TOPICS or QUESTIONS viewers want next
(requests, doubts, "next video on...", "part 2"). Ignore spam, praise and abuse. Max 10, short Tenglish lines.
Comments: {texts[:300]}
Return JSON: {{"requests": ["..."]}}""", temperature=0.2)
        new = [r for r in res.get("requests", []) if isinstance(r, str)]
        brain["requests"] = list(dict.fromkeys(new + brain.get("requests", [])))[:20]
        print("  🙋 viewer requests:", new[:5])
    except Exception as e:
        print("  requests skipped:", str(e)[:120])


# ================================================================== SCORE (5 powers)
KEYS = ["hook", "reach", "spread", "value", "follow"]


def ratios(p):
    m = p["metrics"]
    v = max(m.get("views", 0), 1)
    return {"hook": m.get("watch_pct", 0) or 0.0, "reach": v, "spread": m.get("shares", 0) / v * 1000,
            "value": m.get("likes", 0) / v * 1000, "follow": m.get("subs", 0) / v * 1000,
            "talk": m.get("comments", 0) / v * 1000}


def score(brain):
    ready = [p for p in brain["posts"] if p.get("metrics") and p.get("age_hours", 0) >= BC["score_after_hours"]]
    if not ready:
        return
    recent = sorted(ready, key=lambda p: p["published_at"])[-40:]
    med = {k: max(statistics.median([ratios(p)[k] for p in recent]), 1e-6) for k in KEYS}
    brain["baseline"] = {k: round(v, 3) for k, v in med.items()}
    w = BC["weights"]
    for p in ready:
        r = ratios(p)
        rel = {k: min(r[k] / med[k], 5) for k in KEYS}
        p["powers"] = {k: round(v, 2) for k, v in rel.items()}
        p["viral_score"] = round(sum(w[k] * rel[k] for k in KEYS), 3)
        p["hook_score"] = round(0.7 * rel["hook"] + 0.3 * rel["reach"], 3)


# ================================================================== THINK (smart testing)
def weight(p):
    days = age_hours(p) / 24 if p.get("published_at") else 0
    return 0.5 ** (days / BC["recency_half_life_days"])


def samples(brain, metric, key_fn, reel=None):
    out = {}
    for p in brain["posts"]:
        if metric in p and (not reel or p["reel"] == reel):
            k = key_fn(p)
            if k is not None:
                out.setdefault(k, []).append((p[metric], weight(p)))
    return out


def ts_draw(data, prior_mean, prior_sd):
    """Thompson sampling: unsure ideas get wide guesses (tested more), proven ideas get tight ones."""
    if not data:
        return random.gauss(prior_mean, prior_sd * 1.5)
    wsum = sum(w for _, w in data)
    mean = sum(v * w for v, w in data) / wsum
    n_eff = wsum + 1.0
    return random.gauss((mean * wsum + prior_mean) / n_eff, prior_sd / math.sqrt(n_eff))


def choose(brain, dim, options, metric, reel=None, avoid=None):
    st = samples(brain, metric, lambda p: p["labels"].get(dim), reel)
    allv = [v for d in st.values() for v, _ in d]
    pm = statistics.mean(allv) if allv else 1.0
    sd = statistics.pstdev(allv) if len(allv) > 2 else 0.5
    opts = [o for o in options if o != avoid] or options
    draws = {o: ts_draw(st.get(o, []), pm, max(sd, 0.15)) for o in opts}
    best = max(draws, key=draws.get)
    if random.random() < BC.get("explore_floor", 0.1):
        best = random.choice(opts)
    proven = {o: statistics.mean([v for v, _ in st[o]]) for o in opts if len(st.get(o, [])) >= BC["min_tries"]}
    if best not in proven:
        why = "testing (new idea)"
    else:
        why = "proven winner" if best == max(proven, key=proven.get) else "experiment"
    return best, why


def plan(brain, reel):
    last = next((p["labels"] for p in reversed(brain["posts"])), {})
    p = {"reel": reel}
    p["niche"], p["why_niche"] = choose(brain, "niche", NICHES, "viral_score", avoid=last.get("niche"))
    p["title_style"], p["why_title"] = choose(brain, "title_style", CFG["title_styles"], "hook_score")
    p["title_len"], p["why_title_len"] = choose(brain, "title_len", CFG["title_lengths"], "hook_score")
    p["photos"], p["why_photos"] = choose(brain, "photos", ["1", "2"], "hook_score")
    p["market"] = brain.get("market", {}).get(p["niche"], [])
    p["requests"] = brain.get("requests", [])
    p["playbook"] = brain.get("playbook", [])
    p["winners"] = brain.get("winner_formulas", [])
    return p


# ================================================================== LEARN
def short(p):
    return {"title": p.get("title"), "points": p.get("points", [])[:3], "labels": p["labels"],
            "powers": p.get("powers"), "viral": p.get("viral_score")}


def feature_table(brain):
    out = {}
    for dim in ("niche", "title_style", "title_len", "photos", "has_number", "is_question", "hook_type"):
        st = samples(brain, "viral_score", lambda p: p["labels"].get(dim))
        out[dim] = {k: f"{statistics.mean([v for v, _ in d]):.2f} ({len(d)})" for k, d in st.items()}
    return out


def learn(brain):
    scored = [p for p in brain["posts"] if "viral_score" in p]
    today = now().strftime("%Y-%m-%d")
    if len(scored) < 4 or brain.get("learned_on") == today:
        return
    recent = sorted(scored, key=lambda p: p["published_at"])[-60:]
    by_v = sorted(recent, key=lambda p: p["viral_score"], reverse=True)
    by_h = sorted(recent, key=lambda p: p["hook_score"], reverse=True)
    prompt = f"""You are the world's best YouTube Shorts growth analyst for a Telugu channel.
Each Short has 5 powers vs the channel's normal level (1.0 = normal): hook (% of video watched - most important on YouTube),
reach (views), spread (shares), value (likes), follow (subscribers gained).
Find what CAUSES success and failure: niche (money_growth/facts/news/psychology), title words and length, title style,
point style, 1 or 2 photos, numbers/questions in titles. Also compare with what goes viral on other Telugu channels. Only claim patterns the data supports. Recent Shorts matter more.

TOP: {[short(p) for p in by_v[:6]]}
WORST: {[short(p) for p in by_v[-6:]]}
BEST hooks (watched most): {[short(p) for p in by_h[:4]]}
Average scores by feature (number of Shorts): {feature_table(brain)}
What is going viral in Telugu Shorts this week (other channels): {brain.get('market', {})}
Previous rules: {brain.get('playbook', [])}

Return JSON:
{{"rules": ["max 12 short actionable rules for the writer, start each with HOOK:/CONTENT:/NICHE:/AVOID:"],
  "winner_formulas": ["max 3 reusable FORMATS of the best Shorts (structure only, not topic)"],
  "insight": "2-3 sentences in simple English"}}"""
    try:
        res = gemini(prompt, temperature=0.3)
        brain["playbook"] = res.get("rules", [])[:12]
        brain["winner_formulas"] = res.get("winner_formulas", [])[:3]
        brain["insight"] = res.get("insight", "")
        brain["learned_on"] = today
        print("  🧠 learned:", brain["insight"])
    except Exception as e:
        print("  learn step skipped:", e)


# ================================================================== PROTECT
def safety(brain):
    s = CFG["safety"]
    if brain.get("slow_until") and parse_time(brain["slow_until"]) < now():
        brain.pop("slow_until")
        telegram("✅ YouTube slow mode finished. Back to 2 Shorts a day.")
    seen = sorted([p for p in brain["posts"] if p.get("metrics") and p.get("age_hours", 0) >= 48],
                  key=lambda p: p["published_at"])
    n = s["reach_drop_reels"]
    if len(seen) < n + 10 or brain.get("slow_until"):
        return
    base = statistics.median([p["metrics"].get("views", 0) for p in seen[-(n + 20):-n]])
    last = [p["metrics"].get("views", 0) for p in seen[-n:]]
    if base and all(v < base * s["reach_drop_ratio"] for v in last):
        brain["slow_until"] = (now() + timedelta(days=s["slow_mode_days"])).isoformat()
        telegram(f"🚨 YOUTUBE VIEWS DROP\nLast {n} Shorts got under {int(s['reach_drop_ratio'] * 100)}% of your normal views "
                 f"({int(base):,}). Slow mode ON for {s['slow_mode_days']} days (only 1 Short a day).\n"
                 "Check YouTube Studio → Content for any warning / copyright claim.")


def slow_mode(brain):
    return bool(brain.get("slow_until"))


# ================================================================== REPORTS
def best_of(brain, dim, metric, reel=None):
    st = samples(brain, metric, lambda p: p["labels"].get(dim), reel)
    st = {k: v for k, v in st.items() if len(v) >= BC["min_tries"]}
    if not st:
        return "still testing"
    k = max(st, key=lambda x: statistics.mean([v for v, _ in st[x]]))
    return f"{k} ({statistics.mean([v for v, _ in st[k]]):.2f})"


def report(brain, days, title):
    since = [p for p in brain["posts"] if p.get("published_at") and age_hours(p) <= days * 24]
    m = lambda p, k: p.get("metrics", {}).get(k, 0) or 0
    lines = [f"{title} — {now():%d %b %Y}",
             f"Shorts: {len(since)}  |  Views: {sum(m(p, 'views') for p in since):,}  |  "
             f"Subscribers: +{sum(m(p, 'subs') for p in since):,}  |  Likes: {sum(m(p, 'likes') for p in since):,}"]
    scored = [p for p in since if "viral_score" in p]
    if scored:
        t = max(scored, key=lambda p: p["viral_score"])
        lines.append(f"\n🔥 Best Short: {t.get('title', '').replace('**', '')} "
                     f"({m(t, 'views'):,} views, {m(t, 'watch_pct'):.0f}% watched)")
    lines += ["\n🏆 WINNERS",
              f"Niche: {best_of(brain, 'niche', 'viral_score')}",
              f"Title style: {best_of(brain, 'title_style', 'hook_score')}",
              f"Title length: {best_of(brain, 'title_len', 'hook_score')}",
              f"Photos (1 or 2): {best_of(brain, 'photos', 'hook_score')}",
              f"Title with number: {best_of(brain, 'has_number', 'viral_score')}",
              f"Question title: {best_of(brain, 'is_question', 'viral_score')}"]
    if brain.get("requests"):
        lines.append("\n🙋 Viewers asked for: " + "; ".join(brain["requests"][:5]))
    lines.append(f"\n🧠 {brain.get('insight') or 'Collecting data... (connect your YouTube channel to start learning)'}")
    if brain.get("playbook"):
        lines.append("\n📘 Rules now:\n- " + "\n- ".join(brain["playbook"]))
    if brain.get("slow_until"):
        lines.append(f"\n🐢 Slow mode until {brain['slow_until'][:10]}")
    telegram("\n".join(lines))
    print("\n".join(lines))


def reports(brain):
    today = now().strftime("%Y-%m-%d")
    if now().weekday() == 6 and brain.get("last_report") != today:
        report(brain, 7, "📊 YOUTUBE WEEKLY REPORT")
        brain["last_report"] = today
    if now().day == 1 and brain.get("last_month_report") != today:
        report(brain, 30, "📅 YOUTUBE MONTHLY REPORT")
        brain["last_month_report"] = today


def think(brain):
    print("🧠 YouTube brain thinking...")
    collect(brain)
    score(brain)
    learn(brain)
    safety(brain)
    reports(brain)

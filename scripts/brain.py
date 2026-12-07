"""THE BRAIN: reads results, scores every reel, learns what works, plans the next reel.

Viral score  (title + points)  = reach vs your normal reach  x  (shares, saves, comments quality)
Comment rate (bridge + CTA)    = keyword comments per 1000 people reached   (sales reels only)
"""
import random, statistics
from datetime import datetime

from common import CFG, gemini, ig, now, telegram

METRICS = ["reach", "views", "likes", "comments", "shares", "saved",
           "total_interactions", "ig_reels_avg_watch_time"]


# ------------------------------------------------------------------ 1. COLLECT
def fetch_insights(media_id):
    out = {}
    try:  # all at once (fast)
        data = ig("GET", f"{media_id}/insights", metric=",".join(METRICS))["data"]
        for d in data:
            out[d["name"]] = d["values"][0]["value"] if d.get("values") else d.get("total_value", {}).get("value", 0)
        return out
    except Exception:
        pass
    for m in METRICS:  # one by one (if Instagram renamed/removed a metric)
        try:
            d = ig("GET", f"{media_id}/insights", metric=m)["data"][0]
            out[m] = d["values"][0]["value"] if d.get("values") else d.get("total_value", {}).get("value", 0)
        except Exception:
            pass
    return out


def keyword_commenters(media_id):
    kw = CFG["cta_keyword"].upper()
    users, after = set(), None
    for _ in range(40):  # up to ~2000 comments
        params = {"fields": "text,username", "limit": 50}
        if after:
            params["after"] = after
        res = ig("GET", f"{media_id}/comments", **params)
        for c in res.get("data", []):
            if kw in (c.get("text") or "").upper():
                users.add(c.get("username") or c.get("id"))
        after = res.get("paging", {}).get("cursors", {}).get("after")
        if not res.get("paging", {}).get("next"):
            break
    return len(users)


def collect(brain):
    for p in brain["posts"]:
        if not p.get("media_id") or p.get("final"):
            continue
        age_h = (now() - datetime.fromisoformat(p["published_at"])).total_seconds() / 3600
        try:
            m = fetch_insights(p["media_id"])
            m["keyword_comments"] = keyword_commenters(p["media_id"])
            p["metrics"] = m
            p["age_hours"] = round(age_h)
            if age_h > 24 * 7:
                p["final"] = True  # numbers don't change much after a week
        except Exception as e:
            print(f"  could not read stats for {p['id']}: {e}")


# ------------------------------------------------------------------ 2. SCORE
def score(brain):
    ready = [p for p in brain["posts"] if p.get("metrics") and
             p.get("age_hours", 0) >= CFG["brain"]["score_after_hours"]]
    if not ready:
        return
    recent = sorted(ready, key=lambda p: p["published_at"])[-30:]
    median_reach = statistics.median([max(p["metrics"].get("reach", 0), 1) for p in recent])
    brain["baseline"] = {"median_reach": median_reach}
    for p in ready:
        m = p["metrics"]
        reach = max(m.get("reach", 0), 1)
        quality = (m.get("shares", 0) * 3 + m.get("saved", 0) * 2 + m.get("comments", 0)
                   + m.get("likes", 0) * 0.3) / reach * 1000
        p["viral_score"] = round((reach / median_reach) * (1 + quality / 100), 3)
        if p["reel"] == "B":
            p["comment_rate"] = round(m.get("keyword_comments", 0) / reach * 1000, 3)


# ------------------------------------------------------------------ 3. STATS per idea
def idea_stats(brain, dim, metric, reel=None):
    stats = {}
    for p in brain["posts"]:
        if metric not in p or (reel and p["reel"] != reel):
            continue
        v = p["labels"].get(dim)
        if v is not None:
            stats.setdefault(v, []).append(p[metric])
    return stats


def choose(brain, dim, options, metric, reel=None):
    """Untried ideas first (each gets min_tries), then 80% best / 20% experiment."""
    st = idea_stats(brain, dim, metric, reel)
    planned = {}  # count reels already made but not scored yet, so we don't over-test one idea
    for p in brain["posts"]:
        if metric not in p and (not reel or p["reel"] == reel):
            v = p["labels"].get(dim)
            planned[v] = planned.get(v, 0) + 1
    tries = {o: len(st.get(o, [])) + planned.get(o, 0) for o in options}
    need = [o for o in options if tries[o] < CFG["brain"]["min_tries"]]
    if need:
        low = min(tries[o] for o in need)
        return random.choice([o for o in need if tries[o] == low]), "testing"
    if random.random() < CFG["brain"]["explore_rate"]:
        return random.choice(options), "experiment"
    best = max(options, key=lambda o: statistics.mean(st[o]) if st.get(o) else -1)
    return best, "winner"




# ------------------------------------------------------------------ LAYOUT TEMPLATES (brain can switch; brand look stays locked)
LAYOUTS = ["classic", "statement", "bignum"]


def pick_layout(brain, opts):
    """Test every layout, keep the winners. Competitor-proven layouts get extra test chances."""
    best, why = choose(brain, "layout", opts, "viral_score")
    hint = [h for h in brain.get("layout_hint", []) if h in opts]
    if hint and random.random() < 0.3:
        tries = sum(1 for p in brain["posts"] if p["labels"].get("layout") == hint[0])
        if tries < CFG["brain"]["min_tries"] * 2:
            return hint[0], "competitor-proven layout (testing)"
    return best, why


def plan(brain, reel):
    p = {"reel": reel}
    p["topic_category"], p["why_topic"] = choose(brain, "topic_category", CFG["topic_categories"], "viral_score")
    p["title_style"], p["why_title"] = choose(brain, "title_style", CFG["title_styles"], "viral_score")
    p["layout"], p["why_layout"] = pick_layout(brain, LAYOUTS)
    if reel == "B":
        p["bridge_type"], p["why_bridge"] = choose(brain, "bridge_type", CFG["bridge_types"], "comment_rate", "B")
        p["cta_type"], p["why_cta"] = choose(brain, "cta_type", CFG["cta_types"], "comment_rate", "B")
    return p


# ------------------------------------------------------------------ 4. LEARN (AI analysis)
def short(p):
    return {"reel": p["reel"], "title": p.get("title"), "points": p.get("points", [])[:3],
            "bridge": p.get("bridge"), "cta": p.get("cta"), "labels": p["labels"],
            "viral_score": p.get("viral_score"), "comment_rate": p.get("comment_rate"),
            "reach": p["metrics"].get("reach"), "shares": p["metrics"].get("shares"),
            "saves": p["metrics"].get("saved"), "keyword_comments": p["metrics"].get("keyword_comments")}


def learn(brain):
    scored = [p for p in brain["posts"] if "viral_score" in p]
    today = now().strftime("%Y-%m-%d")
    if len(scored) < 4 or brain.get("learned_on") == today:
        return
    by_v = sorted(scored, key=lambda p: p["viral_score"], reverse=True)
    sales = sorted([p for p in scored if "comment_rate" in p], key=lambda p: p["comment_rate"], reverse=True)
    prompt = f"""You are a world-class Instagram growth analyst for a Telugu page.
Reels have two jobs: VIRAL (title + pure content points) and SALES (bridge + CTA get people to comment "{CFG['cta_keyword']}").
Analyse the data and find what CAUSES success. Look at topic, title wording, hook emotion, point style, bridge and CTA wording.
Only state patterns the data supports. Keep rules short and actionable (they will be given to the writer).

TOP viral reels: {[short(p) for p in by_v[:6]]}
WORST viral reels: {[short(p) for p in by_v[-6:]]}
BEST comment-rate sales reels: {[short(p) for p in sales[:5]]}
WORST comment-rate sales reels: {[short(p) for p in sales[-5:]]}
Previous rules: {brain.get('playbook', [])}

Return JSON: {{"rules": ["max 10 rules, each under 25 words"], "insight": "2-3 sentence summary in simple English"}}"""
    try:
        res = gemini(prompt, temperature=0.3)
        brain["playbook"] = res.get("rules", [])[:10]
        brain["insight"] = res.get("insight", "")
        brain["learned_on"] = today
        print("  brain updated:", brain["insight"])
    except Exception as e:
        print("  learn step skipped:", e)


# ------------------------------------------------------------------ 5. WEEKLY REPORT (Sunday)
def weekly_report(brain):
    today = now().strftime("%Y-%m-%d")
    if now().weekday() != 6 or brain.get("last_report") == today:
        return
    week = [p for p in brain["posts"] if p.get("published_at") and
            (now() - datetime.fromisoformat(p["published_at"])).days <= 7]
    scored = [p for p in brain["posts"] if "viral_score" in p]

    def best(dim, metric, reel=None):
        st = idea_stats(brain, dim, metric, reel)
        st = {k: v for k, v in st.items() if len(v) >= CFG["brain"]["min_tries"]}
        if not st:
            return "still testing"
        k = max(st, key=lambda x: statistics.mean(st[x]))
        return f"{k} ({statistics.mean(st[k]):.2f})"

    lines = [f"📊 WEEKLY REPORT {today}",
             f"Reels this week: {len(week)}",
             f"Total reach this week: {sum(p.get('metrics', {}).get('reach', 0) for p in week):,}",
             f"'{CFG['cta_keyword']}' comments this week: {sum(p.get('metrics', {}).get('keyword_comments', 0) for p in week)}"]
    if scored:
        top = max(scored[-14:], key=lambda p: p["viral_score"])
        lines.append(f"\n🔥 Most viral: {top.get('title')} (score {top['viral_score']})")
        bs = [p for p in scored[-14:] if "comment_rate" in p]
        if bs:
            tb = max(bs, key=lambda p: p["comment_rate"])
            lines.append(f"💰 Best seller: {tb.get('title')} ({tb['comment_rate']} comments/1000)")
    lines += ["\n🏆 WINNERS SO FAR",
              f"Topic: {best('topic_category', 'viral_score')}",
              f"Title style: {best('title_style', 'viral_score')}",
             f"Layout: {best('layout', 'viral_score')}",
              f"Bridge: {best('bridge_type', 'comment_rate', 'B')}",
              f"CTA: {best('cta_type', 'comment_rate', 'B')}",
              f"\n🧠 Insight: {brain.get('insight', 'collecting data...')}"]
    if brain.get("playbook"):
        lines.append("\n📘 Rules the brain follows now:\n- " + "\n- ".join(brain["playbook"]))
    telegram("\n".join(lines))
    brain["last_report"] = today
    print("\n".join(lines))


def think(brain):
    """Run the whole brain cycle."""
    print("🧠 Brain: collecting stats...")
    collect(brain)
    score(brain)
    learn(brain)
    weekly_report(brain)

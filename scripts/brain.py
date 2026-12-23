"""THE BRAIN (reels) — SEE · THINK · PROTECT · REPORT

SEE      reads every post's stats (also posts you posted by hand), follower online hours
THINK    4 powers per post (reach, shares, saves, follows), recent results count more, smart testing (Thompson sampling), winning pairs
PROTECT  reach-drop alarm -> slow mode
REPORT   weekly (Sunday) + monthly (1st) Telegram reports
"""
import difflib, math, random, re, statistics
from datetime import datetime, timedelta

import json, sys
from pathlib import Path

from common import CFG, char_catalog, gemini, ig, ig_user, instagram_ready, is_audio, music_tracks, now, telegram

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "insights" / "scripts"))
BC = {"explore_floor": 0.1, "min_tries": 3, "score_after_hours": 48, "recency_half_life_days": 30,
      "weights": {"reach": 0.3, "spread": 0.3, "value": 0.2, "follow": 0.2}, **CFG["brain"]}
SAFETY = {"reach_drop_reels": 6, "reach_drop_ratio": 0.3, "slow_mode_days": 5, **CFG.get("safety", {})}
ROOT = Path(__file__).resolve().parents[1]
OTHER_BRAIN = Path(__file__).resolve().parents[1] / "carousel" / "brain" / "brain.json"   # the carousel brain
ENGAGE_OPTIONS = ["none", "save", "share", "follow"]


def goal_weights():
    try:
        import control
        return control.goal_weights()
    except Exception:
        return None


def current_goal():
    try:
        import control
        return control.load().get("goal", "balanced")
    except Exception:
        return "balanced"
METRICS = ["reach", "views", "likes", "comments", "shares", "saved", "follows",
           "total_interactions"]


def parse_time(s):
    s = s.replace("Z", "+00:00")
    if re.search(r"[+-]\d{4}$", s):
        s = s[:-2] + ":" + s[-2:]
    return datetime.fromisoformat(s)


def age_hours(p):
    return (now() - parse_time(p["published_at"])).total_seconds() / 3600


# ================================================================== SEE
def fetch_insights(media_id):
    out = {}

    def val(d):
        if d.get("values"):
            return d["values"][0]["value"]
        return d.get("total_value", {}).get("value", 0)

    try:
        for d in ig("GET", f"{media_id}/insights", metric=",".join(METRICS))["data"]:
            out[d["name"]] = val(d)
        return out
    except Exception:
        pass
    for m in METRICS:  # one by one, skip metrics Instagram doesn't give
        try:
            out[m] = val(ig("GET", f"{media_id}/insights", metric=m)["data"][0])
        except Exception:
            pass
    return out


def keyword_commenters(media_id):
    kw = CFG["cta_keyword"].upper()
    users, after = set(), None
    for _ in range(40):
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


def norm(t):
    return re.sub(r"\s+", " ", (t or "")).strip()[:120]


def link_manual_posts(brain, uid):
    """Posts you made by hand (Telegram mode) -> find them on Instagram by caption and learn from them too."""
    waiting = [p for p in brain["posts"] if p.get("manual") and not p.get("media_id")]
    if not waiting:
        return
    media, after = [], None
    for _ in range(4):
        params = {"fields": "id,caption,timestamp,media_product_type", "limit": 50}
        if after:
            params["after"] = after
        res = ig("GET", f"{uid}/media", **params)
        media += res.get("data", [])
        after = res.get("paging", {}).get("cursors", {}).get("after")
        if not res.get("paging", {}).get("next"):
            break
    used = {p.get("media_id") for p in brain["posts"]}
    for p in waiting:
        best, best_r = None, 0.0
        for m in media:
            if m["id"] in used:
                continue
            r = difflib.SequenceMatcher(None, norm(p["caption"]), norm(m.get("caption"))).ratio()
            if r > best_r:
                best, best_r = m, r
        if best and best_r >= 0.75:
            p["media_id"], p["published_at"] = best["id"], parse_time(best["timestamp"]).isoformat()
            used.add(best["id"])
            print(f"  linked hand-posted carousel {p['id']} -> {best['id']} ({best_r:.0%} caption match)")


def follower_hours(brain, uid):
    try:
        d = ig("GET", f"{uid}/insights", metric="online_followers", period="lifetime")["data"][0]
        v = d["values"][-1]["value"]
        if v:
            brain["online_hours"] = v
    except Exception:
        pass


def collect(brain):
    if not instagram_ready():
        return
    uid, _ = ig_user()
    link_manual_posts(brain, uid)
    follower_hours(brain, uid)
    for p in brain["posts"]:
        if not p.get("media_id") or p.get("final"):
            continue
        try:
            m = fetch_insights(p["media_id"])
            m["keyword_comments"] = keyword_commenters(p["media_id"])
            p["metrics"], p["age_hours"] = m, round(age_hours(p))
            if 18 <= p["age_hours"] <= 36 and "reach_24h" not in p:
                p["reach_24h"] = m.get("reach", 0)  # speed check
            if p["age_hours"] > 24 * 7:
                p["final"] = True
        except Exception as e:
            print(f"  could not read stats for {p['id']}: {e}")


# ================================================================== SCORE (5 powers)
def ratios(p):
    m = p["metrics"]
    r = max(m.get("reach", 0), 1)
    return {"reach": r, "spread": m.get("shares", 0) / r * 1000,
            "value": m.get("saved", 0) / r * 1000, "follow": m.get("follows", 0) / r * 1000,
            "sales": m.get("keyword_comments", 0) / r * 1000}


def score(brain):
    ready = [p for p in brain["posts"] if p.get("metrics") and p.get("age_hours", 0) >= BC["score_after_hours"]]
    if not ready:
        return
    recent = sorted(ready, key=lambda p: p["published_at"])[-40:]
    keys = ["reach", "spread", "value", "follow"]
    med = {k: max(statistics.median([ratios(p)[k] for p in recent]), 1e-6) for k in keys}
    brain["baseline"] = {k: round(v, 3) for k, v in med.items()}
    sales_vals = [ratios(p)["sales"] for p in recent if p["reel"] == "B" and ratios(p)["sales"] > 0]
    med_sales = statistics.median(sales_vals) if sales_vals else None
    w = goal_weights() or BC["weights"]          # the goal you set in Telegram (/goal) decides what "success" means
    for p in ready:
        r = ratios(p)
        rel = {k: min(r[k] / med[k], 5) for k in keys}
        rel["sales"] = min(r["sales"] / med_sales, 5) if (p["reel"] == "B" and med_sales) else 1.0
        p["powers"] = {k: round(v, 2) for k, v in rel.items()}
        p["powers"]["sales"] = round(r["sales"], 2)
        p["viral_score"] = round(sum(w.get(k, 0) * rel[k] for k in keys + ["sales"]), 3)
        if p["reel"] == "B":
            p["comment_rate"] = round(r["sales"], 3)


# ================================================================== THINK (smart testing)
def weight(p):
    days = age_hours(p) / 24 if p.get("published_at") else 0
    return 0.5 ** (days / BC["recency_half_life_days"])   # newer results count more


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
    post_mean = (mean * wsum + prior_mean) / n_eff
    return random.gauss(post_mean, prior_sd / math.sqrt(n_eff))


def choose(brain, dim, options, metric, reel=None, avoid=None):
    st = samples(brain, metric, lambda p: p["labels"].get(dim), reel)
    allv = [v for d in st.values() for v, _ in d]
    pm = statistics.mean(allv) if allv else 1.0
    sd = statistics.pstdev(allv) if len(allv) > 2 else 0.5
    bad = set(avoid) if isinstance(avoid, (list, tuple, set)) else {avoid}
    opts = [o for o in options if o not in bad] or list(options)
    # AUTO-RETIRE: an idea tried 5+ times that stays far below normal is dropped (keep at least 2 options)
    alive = [o for o in opts if not (len(st.get(o, [])) >= 5 and statistics.mean(v for v, _ in st[o]) < 0.4)]
    if len(alive) >= 2:
        opts = alive
    # PRIORS: start from what the page's own viral reels already proved (config priors), not from zero
    pri = (CFG.get("priors") or {}).get(dim, {})
    draws = {o: ts_draw(st.get(o, []), pri.get(o, pm), max(sd, 0.15)) for o in opts}
    best = max(draws, key=draws.get)
    if random.random() < BC.get("explore_floor", 0.1):   # always keep 10% surprise tests (no overfitting)
        best = random.choice(opts)
    proven = {o: statistics.mean([v for v, _ in st[o]]) for o in opts if len(st.get(o, [])) >= BC["min_tries"]}
    if best not in proven:
        why = "testing (new idea)"
    else:
        why = "proven winner" if best == max(proven, key=proven.get) else "experiment"
    return best, why


def choose_pair(brain):
    """Bridge + CTA chosen together: some pairs work better together."""
    bridge, why_b = choose(brain, "bridge_type", CFG["bridge_types"], "comment_rate", "B")
    pairs = samples(brain, "comment_rate",
                    lambda p: (p["labels"].get("bridge_type"), p["labels"].get("cta_type")), "B")
    single = samples(brain, "comment_rate", lambda p: p["labels"].get("cta_type"), "B")
    allv = [v for d in single.values() for v, _ in d]
    pm = statistics.mean(allv) if allv else 1.0
    sd = max(statistics.pstdev(allv) if len(allv) > 2 else 0.5, 0.15)
    draws = {}
    for c in CFG["cta_types"]:
        pd = pairs.get((bridge, c), [])
        draws[c] = ts_draw(pd if len(pd) >= BC["min_tries"] else single.get(c, []), pm, sd)
    cta = max(draws, key=draws.get)
    return bridge, why_b, cta, ("winning pair" if len(pairs.get((bridge, cta), [])) >= BC["min_tries"] else "testing")




# ------------------------------------------------------------------ LAYOUT TEMPLATES (brain can switch; brand look stays locked)
LAYOUTS = ["classic", "statement", "bignum", "poster", "tag"]   # poster = big character on top (8.7M style), tag = yellow title box (2.3M style)


def pick_layout(brain, opts):
    """Test every layout, keep the winners. Competitor-proven layouts get extra test chances."""
    best, why = choose(brain, "layout", opts, "viral_score")
    hint = [h for h in brain.get("layout_hint", []) if h in opts]
    if hint and random.random() < 0.3:
        tries = sum(1 for p in brain["posts"] if p["labels"].get("layout") == hint[0])
        if tries < BC["min_tries"] * 2:
            return hint[0], "competitor-proven layout (testing)"
    return best, why


def plan(brain, reel):
    last = next((p["labels"] for p in reversed(brain["posts"])), {})
    p = {"reel": reel}
    recent_cats = [x["labels"].get("topic_category") for x in brain["posts"][-2:]]
    p["topic_category"], p["why_topic"] = choose(brain, "topic_category", CFG["topic_categories"], "viral_score",
                                                 avoid=recent_cats)       # never the same family 3 times in a row
    p["title_style"], p["why_title"] = choose(brain, "title_style", CFG["title_styles"], "viral_score")
    wk = (CFG.get("week_test") or {}).get("layouts")
    if wk:   # ONE THING AT A TIME: the layout is fixed for the whole week (rotates weekly), so only the topic family is tested
        p["layout"] = wk[now().isocalendar()[1] % len(wk)]
        p["why_layout"] = f"week test: this week every reel uses '{p['layout']}'"
    else:
        p["layout"], p["why_layout"] = pick_layout(brain, LAYOUTS)
    lo, hi = (CFG["reels"][reel]["points"] if isinstance(CFG["reels"][reel]["points"], (list, tuple))
              else [CFG["reels"][reel]["points"]] * 2)
    p["n"], p["why_n"] = choose(brain, "n_points", list(range(lo, hi + 1)), "viral_score", reel)   # brain learns the best point count
    moods = sorted(d.name for d in (ROOT / "assets" / "music").glob("*") if d.is_dir() and any(is_audio(x) for x in d.glob("*")))
    if moods:  # music folders = moods (calm, emotional, ...) -> brain learns which mood gets more reach
        p["music_mood"], p["why_music"] = choose(brain, "music_mood", moods, "viral_score")
    tracks = [t.name for t in music_tracks(p.get("music_mood"))]
    if tracks:   # the brain also learns WHICH SONG gets more reach, and never plays the same song 3 reels in a row
        p["music_track"], p["why_track"] = choose(brain, "music_track", tracks, "viral_score",
                                                  avoid=[x["labels"].get("music_track") for x in brain["posts"][-3:]])
    styles = sorted(char_catalog())
    if styles:
        w = CFG.get("char_style_weights") or {}
        fixed = CFG.get("fixed_char_style")
        if fixed:                           # one thing at a time: the character style never changes
            p["char_style"] = fixed if fixed in styles else styles[0]
            p["why_style"] = "fixed (one thing at a time)"
        elif any(k in w for k in styles):     # fixed mix chosen by you: mostly close-up characters
            p["char_style"] = random.choices(styles, weights=[max(float(w.get(k, 0.05)), 0.01) for k in styles])[0]
            p["why_style"] = "your setting: mostly close-up"
        else:                               # no fixed mix: the brain learns which one the audience likes
            p["char_style"], p["why_style"] = choose(brain, "char_style", styles, "viral_score")
    if reel == "B":
        p["bridge_type"], p["why_bridge"], p["cta_type"], p["why_cta"] = choose_pair(brain)
    p["playbook"] = brain.get("playbook", [])
    p["winners"] = brain.get("winner_formulas", [])
    return p


# ================================================================== LEARN (AI analyst)
def short(p):
    return {"reel": p["reel"], "title": p.get("title"), "points": (p.get("points") or [])[:7],
            "caption": (p.get("caption") or "")[:90],
            "bridge": p.get("bridge"), "cta": p.get("cta"), "labels": p["labels"],
            "powers": p.get("powers"), "viral": p.get("viral_score"), "comment_rate": p.get("comment_rate")}


def other_rules():
    try:
        return json.loads(OTHER_BRAIN.read_text(encoding="utf-8")).get("playbook", [])[:8]
    except Exception:
        return []


def learn(brain):
    scored = [p for p in brain["posts"] if "viral_score" in p]
    today = now().strftime("%Y-%m-%d")
    if len(scored) < 4 or brain.get("learned_on") == today:
        return
    recent = sorted(scored, key=lambda p: p["published_at"])[-120:]
    by_v = sorted(recent, key=lambda p: p["viral_score"], reverse=True)
    sales = sorted([p for p in recent if "comment_rate" in p], key=lambda p: p["comment_rate"], reverse=True)
    prompt = f"""You are the world's best Instagram growth analyst, working for a Telugu text-reel page (5-second reels: title + points + a mannequin character).
Each reel has 4 powers vs the page's normal level (1.0 = normal): reach, spread (shares),
value (saves), follow. Sales posts also have comment_rate = "{CFG['cta_keyword']}" comments per 1000 reached.
Find what CAUSES success and failure: topic family, title style, hook words, number of points, point length and wording, layout, music mood, caption engagement line, bridge, CTA.
Also compare the automation's reels against the PROVEN PRIOR: say what the best new reels do that the old viral ones also did, and what the worst do differently.
Include 2-3 rules that start with AVOID: for patterns that repeat in the worst reels or that the page has overused.
Only claim patterns the data supports. Recent reels matter more.

PROVEN PRIOR (the page's own older viral reels, 8.7M to 900K views): {CFG.get('winners', [])}
TOP overall: {[short(p) for p in by_v[:10]]}
WORST overall: {[short(p) for p in by_v[-10:]]}
BEST sellers: {[short(p) for p in sales[:4]]}
WORST sellers: {[short(p) for p in sales[-4:]]}
Previous rules: {brain.get('playbook', [])}
CURRENT GOAL set by the owner: {current_goal()} (viral = reach+shares, followers = new followers, sales = START comments, balanced = all). Weigh your rules toward this goal.
Also tested: caption engagement line (none / save / share / follow) on pure-value posts.
Rules that worked on the OTHER format (the carousel page) - reuse only what also fits reels: {other_rules()}
Competitor lessons already given to the writer: {brain.get('market_rules', [])[:6]}

Return JSON:
{{"rules": ["max 12 short actionable rules for the writer, start each with HOOK:/CONTENT:/SALES:/AVOID:"],
  "winner_formulas": ["max 3 reusable FORMATS of the best reels (structure only, not topic), e.g. 'title = shock number + you; points = mistake then consequence'"],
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
    s = SAFETY
    if brain.get("slow_until") and parse_time(brain["slow_until"]) < now():
        brain.pop("slow_until")
        telegram("✅ Slow mode finished. Back to 2 reels a day.")
    seen = sorted([p for p in brain["posts"] if p.get("metrics") and p.get("age_hours", 0) >= 24],
                  key=lambda p: p["published_at"])
    n = s["reach_drop_reels"]
    if len(seen) < n + 10 or brain.get("slow_until"):
        return
    base = statistics.median([p["metrics"].get("reach", 0) for p in seen[-(n + 20):-n]])
    last = [p["metrics"].get("reach", 0) for p in seen[-n:]]
    if base and all(r < base * s["reach_drop_ratio"] for r in last):
        brain["slow_until"] = (now() + timedelta(days=s["slow_mode_days"])).isoformat()
        telegram(f"🚨 REACH DROP ALARM\nLast {n} posts got under {int(s['reach_drop_ratio'] * 100)}% of your normal reach "
                 f"({int(base):,}).\nInstagram may be limiting the account. Slow mode ON for {s['slow_mode_days']} days "
                 "(only the evening sales post).\n\nPlease check: Instagram → Settings → Account Status. "
                 "Remove any post it flags.")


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
    m = lambda p, k: p.get("metrics", {}).get(k, 0)
    lines = [f"{title} — {now():%d %b %Y}",
             f"Posts: {len(since)}  |  Reach: {sum(m(p, 'reach') for p in since):,}  |  "
             f"Shares: {sum(m(p, 'shares') for p in since):,}  |  '{CFG['cta_keyword']}' comments: "
             f"{sum(m(p, 'keyword_comments') for p in since):,}"]
    scored = [p for p in since if "viral_score" in p]
    if scored:
        t = max(scored, key=lambda p: p["viral_score"])
        lines.append(f"\n🔥 Most viral: {t.get('title', '').replace('**', '')} (x{t['viral_score']})")
        s = [p for p in scored if "comment_rate" in p]
        if s:
            b = max(s, key=lambda p: p["comment_rate"])
            lines.append(f"💰 Best seller: {b.get('title', '').replace('**', '')} ({b['comment_rate']}/1000)")
    lines.append(f"🎯 Brain goal: {current_goal()}")
    lines += ["\n🏆 WINNERS",
              f"Topic: {best_of(brain, 'topic_category', 'viral_score')}",
              f"Music mood: {best_of(brain, 'music_mood', 'viral_score')}",
              f"Layout: {best_of(brain, 'layout', 'viral_score')}",
              f"Title style: {best_of(brain, 'title_style', 'viral_score')}",
              f"Caption line (save/share/follow): {best_of(brain, 'engage', 'viral_score')}",
              f"Hook type: {best_of(brain, 'hook_type', 'viral_score')}",
              f"Bridge: {best_of(brain, 'bridge_type', 'comment_rate', 'B')}",
              f"CTA: {best_of(brain, 'cta_type', 'comment_rate', 'B')}"]
    if brain.get("online_hours"):
        top = sorted(brain["online_hours"].items(), key=lambda kv: -kv[1])[:3]
        lines.append("⏰ Followers most online (hour, Instagram time): " + ", ".join(h for h, _ in top))
    lines.append(f"\n🧠 {brain.get('insight') or 'Collecting data... (numbers arrive from Buffer + the Instagram Radar after about 2 days)'}")
    if brain.get("playbook"):
        lines.append("\n📘 Rules now:\n- " + "\n- ".join(brain["playbook"]))
    if brain.get("slow_until"):
        lines.append(f"\n🐢 Slow mode until {brain['slow_until'][:10]}")
    telegram("\n".join(lines))
    print("\n".join(lines))


def reports(brain):
    today = now().strftime("%Y-%m-%d")
    if now().weekday() == 6 and brain.get("last_report") != today:
        report(brain, 7, "📊 REEL WEEKLY REPORT")
        brain["last_report"] = today
    if now().day == 1 and brain.get("last_month_report") != today:
        report(brain, 30, "📅 REEL MONTHLY REPORT")
        brain["last_month_report"] = today


def think(brain):
    print("🧠 Brain v2 thinking...")
    collect(brain)
    score(brain)
    learn(brain)
    safety(brain)
    reports(brain)

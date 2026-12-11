"""THE MAKER (YouTube Shorts): topic -> 3 drafts -> judge -> hook power-up -> fact check -> photos -> 6s video.

Layout 1080x1920 (white):  top 30% = 1 or 2 real photos | title (1-2 red words) + red line | points appear one by one
"""
import base64, difflib, html, json, random, re, shutil, subprocess
from pathlib import Path

import requests

from common import (CFG, EMB_FILE, POSTS, REPO, ROOT, cosine, embed, find_photos, gemini, gemini_search, now,
                    photo_keys_ready, photo_used)

W, H = CFG["size"]["width"], CFG["size"]["height"]
L = CFG["layout"]
TE = re.compile(r"[ఀ-౿]")


# ================================================================== 1. TOPIC (never repeats)
def calendar_hint():
    d = now()
    tips = []
    if d.day <= 3:
        tips.append("salary just came")
    if d.day >= 25:
        tips.append("month end, money tight")
    tips.append({1: "New Year goals; Sankranti", 2: "exam pressure", 3: "exams; Ugadi", 4: "results; summer",
                 5: "results; admissions", 6: "colleges reopen; job hunting", 7: "monsoon; mid-year check",
                 8: "Independence Day", 9: "festive season; Vinayaka Chavithi", 10: "Dasara; bonus",
                 11: "Diwali", 12: "year end; next year plans"}[d.month])
    return f"Today is {d:%A %d %B %Y}. Timely angles you MAY use if natural: " + "; ".join(tips) + "."


def trends():
    try:
        r = requests.get("https://trends.google.com/trending/rss?geo=IN", timeout=20)
        return re.findall(r"<title>([^<]+)</title>", r.text)[1:16]
    except Exception:
        return []


def old_topics(brain):
    old = [p["topic"] for p in brain["posts"]]
    for other in (REPO / "brain" / "brain.json", REPO / "carousel" / "brain" / "brain.json"):  # reels + carousels
        if other.exists():
            try:
                old = [p["topic"] for p in json.loads(other.read_text(encoding="utf-8"))["posts"]][-100:] + old
            except Exception:
                pass
    return old


def is_new(topic, vec, old_vecs, old):
    if vec is not None and old_vecs:
        return max(cosine(vec, v) for v in old_vecs) < CFG["brain"]["topic_similarity_limit"]
    return all(difflib.SequenceMatcher(None, topic.lower(), t.lower()).ratio() < 0.6 for t in old)


def remember(topic, vec):
    if vec is None:
        return
    vectors = json.loads(EMB_FILE.read_text()) if EMB_FILE.exists() else {}
    vectors[topic] = vec
    EMB_FILE.parent.mkdir(exist_ok=True)
    EMB_FILE.write_text(json.dumps(vectors))


def first_new(cands, brain):
    old = old_topics(brain)
    vectors = json.loads(EMB_FILE.read_text()) if EMB_FILE.exists() else {}
    old_vecs = [vectors[x] for x in old if x in vectors]
    vecs = embed([c["topic"] if isinstance(c, dict) else c for c in cands]) if cands else None
    for i, c in enumerate(cands):
        t = c["topic"] if isinstance(c, dict) else c
        v = vecs[i] if vecs else None
        if is_new(t, v, old_vecs, old):
            remember(t, v)
            return c
    return None


def news_topic(brain):
    """Real news of today via Gemini + Google Search. Returns {"topic", "facts", "source"} or None."""
    res = gemini_search(f"""Today is {now():%d %B %Y}. Using Google Search, find 8 REAL news stories from the last 2 days that
Telugu youth (18-35, AP & Telangana) would find useful or interesting: jobs, exams, tech, AI, money, science, India, education.
STRICTLY NO politics, elections, crime, deaths, accidents, disasters, religion, or celebrity gossip.
Return JSON: {{"stories": [{{"topic": "short Tenglish line", "facts": ["5 short TRUE facts with exact numbers/dates from the news"],
"source": "news site name"}}]}}""")
    stories = [s for s in (res or {}).get("stories", []) if isinstance(s, dict) and s.get("facts")]
    return first_new(stories, brain)


def pick_topic(brain, plan):
    if plan["niche"] == "news":
        s = news_topic(brain)
        if s:
            plan["news"] = s
            return s["topic"]
        print("  no safe news found today -> making a psychology Short instead")
        plan["niche"] = "psychology"
    extra = calendar_hint()
    t = trends() if random.random() < CFG["create"]["trend_chance"] else []
    if t:
        extra += f"\nTrending in India now (use ONE only if it fits the niche and audience; else ignore): {t}"
    if plan.get("winners"):
        extra += f"\nFormats that went viral on this channel (reuse the FORMAT, NEW idea): {plan['winners']}"
    demand = search_demand(plan["niche"]) if CFG["create"].get("search_demand", True) else []
    plan["searches"] = demand
    if demand:
        extra += f"\nWhat Telugu people are SEARCHING on YouTube right now (real demand, use these angles): {demand}"
    if plan.get("market"):
        extra += ("\nTop viral Telugu Shorts THIS WEEK in this niche (title, views). Learn the ANGLE and emotion, "
                  f"never copy: {plan['market'][:10]}")
    if plan.get("requests"):
        extra += f"\nYour own viewers asked for these in comments (strong priority if they fit the niche): {plan['requests'][:8]}"
    old = old_topics(brain)
    for attempt in range(3):
        res = gemini(f"""Give 15 fresh, highly viral YouTube Shorts topic ideas for a Telugu channel.
Audience: {CFG['page']['audience']}.
Niche: {CFG['niches'][plan['niche']]}.
Each Short = a bold title + {plan.get('n', 5)} short points people read in 6 seconds and replay.
{extra}
Each topic = one short line in Tenglish. Best first.
Do NOT repeat or rephrase these used topics: {old[-150:]}
Return JSON: {{"topics": ["..."]}}""")
        if isinstance(res, list):                       # Gemini sometimes returns a bare list
            res = {"topics": [t for t in res if isinstance(t, str)] or
                   [t.get("topic") or t.get("title", "") for t in res if isinstance(t, dict)]}
        x = first_new([t.strip() for t in res.get("topics", []) if isinstance(t, str) and t.strip()], brain)
        if x:
            return x
        print(f"  topics too similar to old ones, asking again ({attempt + 1})")
    raise RuntimeError("Could not find a brand-new topic")


FACT_NICHES = ("daily_life", "health_habits", "hidden_secrets")      # these get a Google-Search fact check

SEEDS = {"daily_life": ["telugu useful information", "meeku teliyani vishayalu", "free services india telugu", "telugu tips"],
         "business_ideas": ["business ideas telugu", "small business telugu", "low investment business telugu", "village business ideas telugu"],
         "beliefs_traits": ["telugu beliefs", "adrushtam signs telugu", "vastu telugu", "pedda lu cheppina matalu"],
         "health_habits": ["health tips telugu", "daily habits telugu", "sleep tips telugu", "exercise challenge telugu"],
         "relationships": ["husband wife tips telugu", "marriage tips telugu", "family relationship telugu"],
         "hidden_secrets": ["facts in telugu", "telugu facts", "amazing facts telugu", "unknown facts telugu"],
         "psychology": ["psychology facts telugu", "telugu life lessons", "relationship telugu", "human psychology telugu"]}


def search_demand(niche):
    """YouTube search suggestions (free): what people actually type in the search box today."""
    out = []
    for q in SEEDS.get(niche, []):
        try:
            r = requests.get("https://suggestqueries.google.com/complete/search",
                             params={"client": "firefox", "ds": "yt", "q": q, "hl": "te"}, timeout=15)
            out += [x for x in r.json()[1] if x.lower() != q]
        except Exception:
            pass
    return list(dict.fromkeys(out))[:20]


# ================================================================== 2. WRITE + JUDGE + HOOK
def write(brain, plan, topic, feedback=""):
    reel, n = plan["reel"], plan.get("n", 5)
    fmt = CFG["formats"].get(plan.get("format"), CFG["formats"]["must_know"])
    wlo, whi = fmt.get("words", [3, 10])
    recent = [p["title"].replace("**", "") for p in brain["posts"][-10:]]
    rules = "PROVEN on this channel (own top Shorts, millions of views) - ALWAYS follow:\n" + "\n".join(f"- {r}" for r in CFG.get("seed_rules", []))
    rules += "\nTop Shorts of this channel (copy the STYLE of title, never the words):\n" + "\n".join(f"- {w}" for w in CFG.get("winners", []))
    rules += "\nLearned from recent results:\n" + ("\n".join(f"- {r}" for r in brain.get("playbook", [])) or "- (no data yet)")
    mr = brain.get("market_rules", [])
    if mr:
        rules += "\nFormulas that are going viral on competitor Shorts (copy the STRUCTURE, never their words):\n" + "\n".join(f"- {r}" for r in mr[:8])
    rules += "\nBRAND LOCK: layout is always 1-2 photos on top, bold title, then points. Text only on screen. Never mention selling or products."
    facts = ""
    if plan.get("news"):
        facts = (f"\nUSE ONLY THESE REAL FACTS (from {plan['news'].get('source', 'news')}); do not add anything not here:\n"
                 + "\n".join(f"- {f}" for f in plan["news"]["facts"]))
    elif plan["niche"] in FACT_NICHES:
        facts = "\nOnly well-known, 100% TRUE, checkable facts. No made-up numbers. If unsure, leave it out."
    prompt = f"""You write viral Telugu YouTube Shorts (text on screen, no voice). Channel {CFG['page']['handle']}.
Audience: {CFG['page']['audience']}
Language: {CFG['page']['language_style']}
Niche: {CFG['niches'][plan['niche']]}
Write {CFG['create']['drafts']} DIFFERENT drafts on the topic: "{topic}" {facts}
Title style: {plan['title_style']}
FORMAT of this Short ({plan.get('format', 'list')}): {fmt['how']}

ORIGINALITY (YouTube rejects generic, repeated, template content - so this matters):
- Give a real point of view and at least one SPECIFIC, concrete example from daily Telugu life (job, college, salary, family, phone habits). No textbook or motivational-poster lines.
- Every point must say something a viewer can actually use or feel. Never pad.
- Do not start two points with the same word. Do not reuse the structure of these recent titles: {recent}

Rules:
- title: in Telugu script, length {plan.get('title_len', 'max 8 words')}, very bold hook (a promise or curiosity from real life). Wrap 1-2 key words in **double stars** (shown in red).
- points: exactly {n}. Each {wlo}-{whi} words (SHORT lines), Telugu script, one clear idea, easy to read fast. No numbering inside the text. Pure value, nothing to sell.
- photos: {plan['photos']} English photo search phrase(s) for real stock photos that match the title (people, objects, places).
- yt_title: YouTube title in TELUGU SCRIPT, general spoken Telugu (simple English words allowed, written in Telugu script), max 60 characters, curiosity, no clickbait lies. No hashtags.
- description: 2-3 short lines in TELUGU SCRIPT (general spoken Telugu), then one line asking to share and subscribe in Telugu. Do not name any other channel. tags: 6-10 search tags (mix of Telugu-script and English).
- Safety: no rupee amounts as promises, no "earn X per day", no "100%", no guarantees, no get-rich-quick.
  Never use: {CFG['banned_words']}
Lessons from this channel's real results (follow them):
{rules}
{('FIX THESE PROBLEMS FROM YOUR LAST TRY: ' + feedback) if feedback else ''}

Return JSON: {{"drafts": [{{"title": "...", "points": ["..."], "photos": ["..."], "yt_title": "...",
"description": "...", "tags": ["..."]}}]}}"""
    res = gemini(prompt)
    drafts = res.get("drafts") if isinstance(res, dict) else res
    if isinstance(res, dict) and "points" in res:
        drafts = [res]
    return [d for d in (drafts or []) if isinstance(d, dict)]


def judge(brain, plan, drafts):
    if len(drafts) == 1:
        return drafts
    show = [{"n": i, "title": d["title"], "points": d["points"]} for i, d in enumerate(drafts)]
    try:
        res = gemini(f"""You are a strict YouTube Shorts viral judge for a Telugu channel. Audience: {CFG['page']['audience']}.
Viewers see ONE still picture for 6 seconds. Score each draft on: title stops the scroll, points are fast to read, makes people replay and share.
Channel lessons: {brain.get('playbook', []) + brain.get('market_rules', [])[:5]}
Drafts: {json.dumps(show, ensure_ascii=False)}
Return JSON: {{"ranking": [draft numbers best first], "why": "one short line"}}""", temperature=0.2)
        order = [i for i in res.get("ranking", []) if isinstance(i, int) and 0 <= i < len(drafts)]
        order += [i for i in range(len(drafts)) if i not in order]
        print(f"  ⚖️ judge picked draft {order[0]}: {res.get('why', '')}")
        return [drafts[i] for i in order]
    except Exception as e:
        print("  judge unavailable:", e)
        return drafts


def hook_powerup(brain, plan, c):
    """The title decides if people stay: write 5 titles, keep the strongest."""
    try:
        res = gemini(f"""You are the best YouTube Shorts hook writer for Telugu. Audience: {CFG['page']['audience']}.
Points of the Short: {c['points']}
Current title: "{c['title']}"
Write 5 different titles (Telugu script, max 8 words, 1-2 key words in **double stars**) that make a Telugu viewer STOP and READ.
Then judge all 6 (5 new + current) and choose the strongest. Channel lessons: {brain.get('playbook', []) + brain.get('market_rules', [])[:5]}
Return JSON: {{"titles": ["..."], "best": index in titles or -1 if current is best, "hook_type": "question/shock/number/truth/curiosity"}}""",
                     temperature=0.8)
        c["hook_type"] = res.get("hook_type", "")
        b = res.get("best", -1)
        if isinstance(b, int) and 0 <= b < len(res.get("titles", [])):
            new = dict(c, title=res["titles"][b])
            if not check(new, plan, None):
                print(f"  🪝 stronger title: {new['title']}")
                return new
    except Exception as e:
        print("  hook power-up skipped:", str(e)[:120])
    return c


def fact_check(c, plan):
    """facts + news: every point checked with Google Search. Wrong points are fixed or the draft is rejected."""
    if plan["niche"] not in FACT_NICHES or not CFG["create"].get("fact_check", True):
        return []
    res = gemini_search(f"""Fact-check these Telugu points using Google Search. Title: {c['title']}
Points: {json.dumps(c['points'], ensure_ascii=False)}
For each point say if it is TRUE. If false or misleading, give a corrected version in the same style and language (Telugu script).
Return JSON: {{"results": [{{"true": true/false, "fix": "corrected point or empty"}}]}}""")
    if isinstance(res, list):
        res = {"results": res}
    if not isinstance(res, dict) or len(res.get("results", [])) != len(c["points"]):
        print("  fact check not available right now -> switching to a non-fact niche (no risk of wrong facts)")
        return ["__nocheck__"]
    bad = []
    for i, r in enumerate(res["results"]):
        if not r.get("true"):
            if r.get("fix") and TE.search(r["fix"]):
                print(f"  ✔️ fixed point {i + 1}: {r['fix']}")
                c["points"][i] = r["fix"]
            else:
                bad.append(f"point {i + 1} is not true: {c['points'][i]}")
    return bad


# ================================================================== 3. CHECK
SCAM = [r"₹\s*\d", r"\d+\s*(rs|rupees|k\b|lakh|lakhs|crore|వేలు|లక్ష|కోట్లు)\s*(సంపాది|earn|రోజుకి|per)", r"100\s*%",
        r"per\s*day", r"రోజుకి\s*\d{3,}", r"guarantee", r"గ్యారంటీ", r"easy\s*money", r"ఈజీ\s*మనీ", r"get\s*rich",
        r"overnight", r"రాత్రికి\s*రాత్రే"]


def words(t):
    return len(re.sub(r"\*\*", "", t or "").split())


def check(c, plan, brain):
    pr = []
    n = plan.get("n", 5)
    text = " ".join([c.get("title", ""), *c.get("points", []), c.get("yt_title", ""),
                     c.get("description", "")])
    for w in CFG["banned_words"]:
        if w.lower() in text.lower():
            pr.append(f"banned word used: {w}")
    biz = plan.get("format") == "business_numbers"
    if biz and not re.search(r"అంచనా|approx|estimate", text, re.I):
        pr.append("money figures must be marked as estimate (అంచనా)")
    for rx in (SCAM[1:] if biz else SCAM):          # business ideas may show rupee costs, never promises
        m = re.search(rx, text, re.I)
        if m:
            pr.append(f"scam-looking words '{m.group(0)}'")
    t = c.get("title", "")
    if not t or words(t) > 13 or "**" not in t:
        pr.append("title must be max 12 words with 1-2 **red** words")
    if len(TE.findall(t)) < 4:
        pr.append("title must be in Telugu script")
    pts = c.get("points", [])
    if len(pts) != n:
        pr.append(f"need exactly {n} points, got {len(pts)}")
    wlo, whi = CFG["formats"].get(plan.get("format"), {}).get("words", [3, 10])
    for p in pts:
        if not wlo <= words(p) <= whi + 3:
            pr.append(f"point must be {wlo}-{whi} words: {p}")
        if len(TE.findall(p)) < 3:
            pr.append(f"point must be in Telugu script: {p}")
    if not c.get("yt_title"):
        pr.append("yt_title missing")
    elif len(TE.findall(c["yt_title"])) < 5:
        pr.append("yt_title must be in Telugu script (general spoken Telugu)")
    if brain is not None and len(TE.findall(c.get("description", ""))) < 20:
        pr.append("description must be in Telugu script")
    starts = [p.split()[0] for p in pts if p.split()]
    if len(starts) - len(set(starts)) >= 2:
        pr.append("too many points start with the same word, vary the openings")
    if brain:
        head = " ".join(re.sub(r"\*\*", "", t).split()[:2])
        for old in [p["title"] for p in brain["posts"][-8:]]:
            if head and " ".join(re.sub(r"\*\*", "", old).split()[:2]) == head:
                pr.append("title opens like a recent Short, change the first words")
                break
    return pr


def finish_meta(c, plan):
    """YouTube title / description / tags in Telugu (clean, max 5 hashtags, + real search words people use)."""
    t = re.sub(r"#\S+", "", c.get("yt_title") or c["title"].replace("**", "")).strip()
    t = re.sub(r"\s+", " ", t)[:80]
    c["yt_title"] = f"{t} #shorts"
    desc = re.sub(r"#\S+", "", c.get("description", "")).strip()
    strip = lambda x: re.sub(r"[#,.!?\"'*:;()\[\]{}|<>]", "", x).strip()
    tags = [strip(x) for x in c.get("tags", []) if x.strip()][:10]
    tags += [x for x in plan.get("searches", [])[:4] if x not in tags]
    hashtags = " ".join(["#shorts", "#telugu"] + ["#" + x.replace(" ", "") for x in tags[:3] if x])
    c["description"] = f"{desc}\n\n{hashtags}"
    c["tags"] = list(dict.fromkeys(tags + ["telugu", "telugu shorts", "తెలుగు"]))
    return c


# ================================================================== 4. PHOTOS (free, AI picks the best match)
def ai_pick(options, line):
    if len(options) < 2 or not CFG["create"].get("ai_photo_pick", True):
        return options[0] if options else None
    thumbs = []
    for o in options:
        try:
            r = requests.get(o[2], timeout=40)
            r.raise_for_status()
            thumbs.append(base64.b64encode(r.content).decode())
        except Exception:
            thumbs.append(None)
    ok = [i for i, t in enumerate(thumbs) if t]
    if len(ok) < 2:
        return options[ok[0]] if ok else options[0]
    try:
        res = gemini(f"""You pick the top photo for a Telugu YouTube Short. Title: "{line}"
Look at the {len(ok)} photos (numbered 0 to {len(ok) - 1}). Pick the one that best matches the meaning, is eye-catching
and real (not cheesy stock), with no text/watermark/logo. Return JSON: {{"best": number}}""",
                     temperature=0.1, images=[thumbs[i] for i in ok])
        b = int(res.get("best", 0))
        return options[ok[b]] if 0 <= b < len(ok) else options[ok[0]]
    except Exception as e:
        print("  photo pick by AI skipped:", str(e)[:120])
        return options[ok[0]]


def get_photo(query, folder, name, brain, line, orient="portrait"):
    used = set(brain.setdefault("used_photos", []))
    opts = find_photos(query or "thinking young man", used, k=4, orient=orient)
    pick = ai_pick(opts, line)
    if not pick:
        return None
    try:
        r = requests.get(pick[1], timeout=90)
        r.raise_for_status()
        f = folder / f"photo_{name}.jpg"
        f.write_bytes(r.content)
        photo_used(pick)
        brain["used_photos"] = (brain["used_photos"] + [pick[0]])[-3000:]
        return f
    except Exception as e:
        print("  photo download failed:", e)
        return None


# ================================================================== 5. DESIGN (white)
def font_uri(name):
    return "data:font/ttf;base64," + base64.b64encode((ROOT / "assets" / "fonts" / name).read_bytes()).decode()


def esc(t):
    return html.escape(t or "")


def red(t):
    return re.sub(r"\*\*(.+?)\*\*", r'<span class="hl">\1</span>', esc(t))


def img_uri(p):
    return "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()


def page_html(c, photos, look="classic", accent=None):
    th = dict(CFG["theme"])
    if accent:
        th["highlight"] = accent
    top = int(H * L["photo_area"])
    bottom = int(H * L["bottom_safe"])
    ph = [p for p in photos if p]
    def cell(p, style):
        u = img_uri(p)
        return (f'<div class="pic" style="{style}"><div class="bg" style="background-image:url({u})"></div>'
                f'<div class="fg" style="background-image:url({u})"></div></div>')
    if len(ph) >= 2:
        pics = cell(ph[0], f"left:0;width:{W // 2 - 3}px") + cell(ph[1], f"left:{W // 2 + 3}px;right:0")
    elif ph:
        pics = cell(ph[0], "left:0;right:0")
    else:
        pics = '<div class="pic empty" style="left:0;right:0"></div>'
    pts = "".join(f'<li class="pt" data-i="{i}"><span class="n">{i + 1}.</span><span>{esc(p)}</span></li>'
                  for i, p in enumerate(c["points"]))
    rnd = random.Random(7)
    edge_pts = ["0% 100%", f"0% {rnd.randint(25, 55)}%"] + [f"{x}% {rnd.randint(8, 62)}%" for x in range(2, 100, 2)] + \
               [f"100% {rnd.randint(25, 55)}%", "100% 100%"]
    poly = ",".join(edge_pts)
    cta = esc(CFG.get("cta_line", "Follow అవ్వండి"))
    handle_html = f'<div class="handle">{esc(CFG["page"]["handle"])}</div>' if CFG.get("show_handle", False) else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:Rama;src:url({font_uri('Ramabhadra.ttf')})}}
@font-face{{font-family:NotoTe;src:url({font_uri('NotoSansTelugu.ttf')});font-weight:100 900}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;background:{th['background']};overflow:hidden}}
body{{--s:1;color:{th['text']};font-family:NotoTe,sans-serif;position:relative}}
.pic{{position:absolute;top:0;height:{top}px;overflow:hidden}}
.pic .bg{{position:absolute;inset:-40px;background-size:cover;background-position:center;filter:blur(28px) brightness(.95)}}
.pic .fg{{position:absolute;inset:0;background-size:contain;background-position:center top;background-repeat:no-repeat}}
.pic.empty{{background:linear-gradient(135deg,#eee,#ddd)}}
.fade{{position:absolute;left:0;right:0;top:{top - 70}px;height:70px;background:linear-gradient(rgba(255,255,255,0),{th['background']})}}
#box{{position:absolute;left:64px;right:{L['right_safe']}px;top:{top + 40}px;bottom:{bottom}px;overflow:hidden;
     display:flex;flex-direction:column}}
h1{{font-family:Rama,NotoTe;font-weight:400;font-size:calc(var(--s)*88px);line-height:1.55;text-align:center;padding-bottom:calc(var(--s)*14px)}}
.hl{{color:{th['highlight']}}}
.line{{width:150px;height:7px;background:{th['highlight']};border-radius:4px;margin:calc(var(--s)*16px) auto calc(var(--s)*40px);flex:none}}
ul{{list-style:none}}
li{{display:flex;gap:18px;font-size:calc(var(--s)*48px);line-height:1.42;font-weight:600;margin-bottom:calc(var(--s)*26px)}}
.n{{color:{th['highlight']};font-weight:800;min-width:calc(var(--s)*46px)}}
.hide{{visibility:hidden}}

.edge,.cta{{display:none}}
body.torn .fade,body.torn_big .fade,body.torn_dark .fade,body.torn_yellow .fade{{display:none}}
body.torn .edge,body.torn_big .edge,body.torn_dark .edge,body.torn_yellow .edge{{display:block;position:absolute;left:0;right:0;top:{top - 34}px;height:72px;filter:drop-shadow(0 -3px 3px rgba(0,0,0,.30))}}
.edge div{{width:100%;height:100%;background:{th['background']};clip-path:polygon({poly})}}
body.torn h1,body.torn_big h1,body.torn_dark h1,body.torn_yellow h1{{background:#FFD84D;border-radius:12px;padding:6px 22px;font-size:calc(var(--s)*72px);line-height:1.5}}
body.torn_big h1{{font-size:calc(var(--s)*90px)}}
body.torn .line,body.torn_big .line,body.torn_dark .line,body.torn_yellow .line{{display:none}}
body.torn ul,body.torn_big ul,body.torn_dark ul,body.torn_yellow ul{{margin-top:calc(var(--s)*24px)}}
body.torn li,body.torn_dark li,body.torn_yellow li{{font-size:calc(var(--s)*46px);line-height:1.3;margin-bottom:calc(var(--s)*14px);font-weight:700}}
body.torn_big li{{font-size:calc(var(--s)*54px);line-height:1.3;margin-bottom:calc(var(--s)*20px);font-weight:700}}
body.torn .cta,body.torn_big .cta,body.torn_dark .cta,body.torn_yellow .cta{{display:block;margin-top:auto;padding-top:8px;text-align:center;font-size:calc(var(--s)*34px);font-weight:800;color:{th['highlight']}}}
body.torn_dark{{background:#6B0F1A;color:#fff}}
body.torn_dark .edge div{{background:#6B0F1A}}
body.torn_dark li{{color:#fff}} body.torn_dark h1{{color:#111}} body.torn_dark .n,body.torn_dark .cta{{color:#FFD84D}} body.torn_dark .handle{{color:#E8C8CC}}
body.torn_yellow{{background:#FFE23B}}
body.torn_yellow .edge div{{background:#FFE23B}}
body.torn_yellow h1{{background:#fff}} body.torn_yellow .handle{{color:#6b5b00}}
body.cards li{{background:#F3F3F3;border-radius:26px;padding:18px 26px;margin-bottom:{22}px}}
body.big_title h1{{font-size:calc(var(--s)*112px);line-height:1.45}}
body.big_title li{{font-size:calc(var(--s)*44px)}}
.handle{{position:absolute;left:0;right:{L['right_safe']}px;bottom:{bottom - 56}px;text-align:center;font-size:26px;
        color:{th['muted']};font-family:sans-serif;letter-spacing:1px}}
</style></head><body class="{look}">{pics}<div class="fade"></div><div class="edge"><div></div></div>
<div id="box"><h1>{red(c['title'])}</h1><div class="line"></div><ul>{pts}</ul><div class="cta">{cta}</div></div>
{handle_html}</body></html>"""


FIT_JS = """async () => {
  await document.fonts.ready;
  const box = document.getElementById('box');
  const fits = () => box.scrollHeight <= box.clientHeight + 1;
  let s = 1;
  while (!fits() && s > 0.5) { s -= 0.02; document.body.style.setProperty('--s', s); }
  return {ok: fits(), scale: s};
}"""


def render_frames(c, photos, folder, look="classic", accent=None):
    """ONE still picture: photos on top, title, all points visible. (No animation.)"""
    from playwright.sync_api import sync_playwright
    page_file = folder / "page.html"
    page_file.write_text(page_html(c, photos, look, accent), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.goto(page_file.as_uri())
        fit = pg.evaluate(FIT_JS)
        f = folder / "f00.png"
        pg.screenshot(path=str(f))
        b.close()
    page_file.unlink()
    return [f], fit


def make_video(frames, out):
    """6 sec video of ONE still picture: no zoom, no moving text, no effects. Optional music."""
    total = CFG["video_seconds"]
    music = [m for d in (ROOT / "assets" / "music", REPO / "assets" / "music") if d.exists() for m in d.glob("*.mp3")]
    audio = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    tag = "silent"
    if music:
        m = random.choice(music)
        audio, tag = ["-stream_loop", "-1", "-i", str(m)], m.name
    cmd = (["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(frames[0])] + audio +
           ["-t", str(total), "-vf", f"scale={W}:{H},format=yuv420p", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-tune", "stillimage", "-crf", "18", "-c:a", "aac", "-b:a", "128k", "-af", f"afade=t=out:st={total - 0.6}:d=0.6",
            "-shortest", "-movflags", "+faststart", str(out)])
    subprocess.run(cmd, check=True, cwd=out.parent)
    return tag


# ================================================================== 6. MAKE ONE SHORT
def make_short(brain, plan, content=None, photos=None):
    reel = plan["reel"]
    if photos is None and not photo_keys_ready():
        raise RuntimeError("No photo key found. Add UNSPLASH_ACCESS_KEY or PIXABAY_API_KEY in GitHub Secrets.")
    topic = content["topic"] if content else pick_topic(brain, plan)
    print(f"🎯 Short {reel} | niche: {plan['niche']} | topic: {topic}")
    stamp = now().strftime("%Y%m%d-%H%M") + reel
    folder = POSTS / stamp
    folder.mkdir(parents=True, exist_ok=True)

    feedback, c = "", None
    for attempt in range(3):
        drafts = [json.loads(json.dumps(content))] if content else write(brain, plan, topic, feedback)
        good, problems = [], []
        for d in drafts:
            p = check(d, plan, brain)
            (problems.extend(p) if p else good.append(d))
        if content and problems:
            raise RuntimeError(f"Test content failed: {problems}")
        print(f"  {len(good)}/{len(drafts)} drafts passed the quality + safety check")
        for d in (judge(brain, plan, good) if good else []):
            bad = [] if content else fact_check(d, plan)
            if bad == ["__nocheck__"]:
                break
                problems += bad
                continue
            c = d if content else hook_powerup(brain, plan, d)
            break
        if c:
            break
        if good and not content and plan["niche"] in FACT_NICHES and not c:
            import common
            if common.SEARCH_DOWN:
                plan["niche"] = "beliefs_traits"
                plan["format"] = "signs_beliefs"
                plan.pop("news", None)
                topic = pick_topic(brain, plan)
                print(f"  🔁 new niche: beliefs_traits | topic: {topic}")
                feedback = ""
                continue
        feedback = "; ".join(dict.fromkeys(problems))[:1500]
        print(f"  no draft was good enough ({feedback[:300]}), rewriting...")
    if not c:
        raise RuntimeError("Could not write a Short that passes quality check: " + feedback)
    finish_meta(c, plan)

    if photos is None:
        qs = (c.get("photos") or [topic])[: int(plan["photos"])]
        orient = "landscape" if len(qs) == 1 else "portrait"      # shape that fits the picture area -> no cut heads
        photos = [get_photo(q, folder, str(i), brain, c["title"].replace("**", ""), orient) for i, q in enumerate(qs)]
    frames, fit = render_frames(c, photos, folder, plan.get("look", "classic"), plan.get("accent"))
    music = make_video(frames, folder / "short.mp4")
    shutil.copy(frames[-1], folder / "cover.png")
    for f in list(folder.glob("f*.png")) + list(folder.glob("photo_*.jpg")):
        f.unlink()
    if not fit["ok"]:
        print("  ⚠️ text very long, some may be cut")

    labels = {"niche": plan["niche"], "format": plan.get("format", "list"), "look": plan.get("look", "classic"),
              "accent": plan.get("accent", ""), "title_style": plan["title_style"], "photos": plan["photos"],
              "hook_type": c.get("hook_type") or "unknown"}
    t = c["title"].replace("**", "")
    labels.update(title_len=plan.get("title_len", "medium"), has_number="yes" if re.search(r"\d", t) else "no",
                  is_question="yes" if "?" in t else "no")
    entry = {"id": stamp, "reel": reel, "topic": topic, "title": c["title"], "points": c["points"],
             "yt_title": c["yt_title"], "description": c["description"], "tags": c["tags"], "labels": labels,
             "why": {k: v for k, v in plan.items() if k.startswith("why_")}, "music": music,
             "made_on": now().strftime("%Y-%m-%d"), "folder": folder.relative_to(REPO).as_posix(), "published": False}
    brain["posts"].append(entry)
    print(f"✅ Made Short in {folder} (text scale {fit['scale']:.2f})")
    return entry

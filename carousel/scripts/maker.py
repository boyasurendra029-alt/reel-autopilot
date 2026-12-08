"""THE MAKER: new topic -> 3 drafts -> judge -> safety check -> real free photos -> carousel slides (JPG)."""
import base64, difflib, html, json, random, re
from pathlib import Path

import requests

import sys
from common import CFG, EMB_FILE, POSTS, REPO, ROOT, cosine, embed, gemini, now, find_photos, photo_used, photo_keys_ready

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "insights" / "scripts"))
import boost  # noqa: E402

W, H = CFG["size"]["width"], CFG["size"]["height"]
KW = CFG["cta_keyword"]


# ================================================================== 1. TOPIC (never repeats)
def calendar_hint():
    d = now()
    tips = []
    if d.day <= 3:
        tips.append("salary just came: spending and saving habits")
    if d.day >= 25:
        tips.append("month end: money tight, regret about spending")
    tips.append({1: "New Year goals; Sankranti (mid Jan)", 2: "exam pressure; career confusion",
                 3: "exams; Ugadi new beginnings", 4: "results; summer holidays; Ugadi", 5: "results; what next after degree",
                 6: "colleges reopen; job hunting", 7: "monsoon; mid-year goal check", 8: "Independence Day - freedom angle",
                 9: "festive season; Vinayaka Chavithi", 10: "Dasara; bonus season", 11: "Diwali; year almost over",
                 12: "year end: what did you change this year; next year plans"}[d.month])
    return f"Today is {d:%A %d %B %Y}. Timely angles you MAY use if natural: " + "; ".join(tips) + \
        ". Also any Telugu/Indian festival in the next 3 days."


def trends():
    try:
        r = requests.get("https://trends.google.com/trending/rss?geo=IN", timeout=20)
        return re.findall(r"<title>([^<]+)</title>", r.text)[1:16]
    except Exception:
        return []


def is_new(topic, vec, old_vecs, old_topics):
    if vec is not None and old_vecs:
        return max(cosine(vec, v) for v in old_vecs) < CFG["brain"]["topic_similarity_limit"]
    return all(difflib.SequenceMatcher(None, topic.lower(), t.lower()).ratio() < 0.6 for t in old_topics)


def pick_topic(brain, plan):
    today = now().strftime("%Y-%m-%d")
    old = [p["topic"] for p in brain["posts"]]
    reel_brain = REPO / "brain" / "brain.json"   # also never repeat a topic your REELS already used
    if reel_brain.exists():
        try:
            old = [p["topic"] for p in json.loads(reel_brain.read_text(encoding="utf-8"))["posts"]][-150:] + old
        except Exception:
            pass
    vectors = json.loads(EMB_FILE.read_text()) if EMB_FILE.exists() else {}
    extra = calendar_hint()
    t = trends() if random.random() < CFG["create"]["trend_chance"] else []
    if t:
        extra += f"\nTrending in India now (use ONE only if it fits self-improvement/money; else ignore): {t}"
    if plan.get("winners"):
        extra += f"\nFormats that went viral on this page (reuse the FORMAT with a NEW idea): {plan['winners']}"
    for attempt in range(3):
        res = gemini(f"""Give 15 fresh, highly shareable Instagram CAROUSEL topic ideas for a Telugu self-improvement page.
Audience: {CFG['page']['audience']}.
Category: {plan['topic_category']}.
Carousel format: {fmt_desc(plan['format'])}
Pure value that people save and send to friends. Do NOT teach any online skill or business.
{extra}
Each topic = one short line in Tenglish. Best first.
Do NOT repeat or rephrase these used topics: {old[-150:]}
Return JSON: {{"topics": ["..."]}}""")
        cands = [x.strip() for x in res.get("topics", []) if x.strip()]
        vecs = embed(cands) if cands else None
        old_vecs = [vectors[x] for x in old if x in vectors]
        for i, x in enumerate(cands):
            v = vecs[i] if vecs else None
            if is_new(x, v, old_vecs, old):
                if v is not None:
                    vectors[x] = v
                    EMB_FILE.parent.mkdir(exist_ok=True)
                    EMB_FILE.write_text(json.dumps(vectors))
                return x
        print(f"  topics too similar to old ones, asking again ({attempt + 1})")
    raise RuntimeError("Could not find a brand-new topic")


# ================================================================== 2. WRITE (3 drafts) + JUDGE
def fmt_desc(fmt):
    if fmt == "pairs":
        return (f"{CFG['pairs_items']} situation->action habit pairs. Each pair = slide 1 'problem situation,' over "
                f"'simple action.' (2-4 words each), then a WHY? slide with {CFG['why_points']} short reasons.")
    return (f"cover title + {CFG['list_items']} point slides; each point slide = heading + 3 short bullets + "
            "1 punchy tip line, then a strong closing line.")


SCHEMA = {
    "pairs": '''{"title": "one-line summary hook of the carousel",
 "items": [{"problem": "morning lechaka,", "action": "sunlight loki vellu.",
            "why": ["Morning light **resets** your body clock", "..."],
            "photo_problem": "english photo search words", "photo_action": "...", "photo_why": "..."}],
 "bridge": ["...", "..."], "cta": "...", "photo_end": "...", "caption": "..."}''',
    "list": '''{"title": "4 M's ela **control** cheyali?", "cover_sub": "MIND • MOVEMENT • MONEY • MEALS", "photo_cover": "...",
 "items": [{"heading": "Ni **mind** ni control chey.", "bullets": ["...", "...", "..."], "tip": "short punchy line",
            "photo": "english photo search words"}],
 "closing": "strong closing line", "bridge": ["...", "..."], "cta": "...", "photo_end": "...", "caption": "..."}''',
}


def recent_ctas(brain):
    return [p["cta"] for p in brain["posts"][-14:] if p.get("cta")]


def write(brain, plan, topic, feedback=""):
    reel, fmt = plan["reel"], plan["format"]
    n = CFG["pairs_items"] if fmt == "pairs" else CFG["list_items"]
    rules = "BRAND LOCK: the lessons below change only the WORDS, hook, order and number of ideas. Layout, colours, fonts, photo style and watermark are fixed by the system - never mention or ask for them.\n" + "\n".join(f"- {r}" for r in brain.get("playbook", []) + brain.get("market_rules", [])) or "- (no data yet, use proven viral style)"
    if fmt == "pairs":
        shape = f"""- Exactly {n} items. problem = a feeling/situation ending with a comma (2-4 words, lowercase).
  action = one simple physical action ending with a full stop (2-4 words). Like "stressed ga anipisthe, / gym ki vellu."
- why = exactly {CFG['why_points']} reasons, each 4-9 words, in TENGLISH (Telugu words in English letters mixed with
  simple English), like "Body lo unna **stress release** avthadhi", "Night **sleep deep** ga vasthadhi".
  NOT full English sentences. Wrap 1-2 key words in **double stars** (become bold).
- Photo words: real-life cinematic, dark and moody, ONE man (or his silhouette), no text in photo.
  photo_problem shows the problem moment, photo_action shows the action, photo_why is calm/atmospheric."""
    else:
        shape = f"""- title: max 7 words, wrap 1 key word in **double stars**. cover_sub: 2-5 keywords in CAPS joined by " • ".
- Exactly {n} items. heading: 3-6 words, wrap the key word in **double stars** (becomes underlined).
  bullets: exactly 3, each 5-11 words, simple and practical. tip: 4-9 words, punchy truth.
- closing: 8-16 words, powerful line that sums up everything.
- Photo words: real-life cinematic, dark and moody, one man, matching each slide. No text in photo."""
    sales = ""
    if reel == "B":
        sales = f"""- LAST SLIDE (sales): bridge = exactly 2 short lines (5-12 words each) in style: {plan['bridge_type']}.
  It connects the feeling of the content to: {CFG['product_hint']}. Hint lightly, NEVER name the skill.
- cta: one line in style "{plan['cta_type'].replace('KEYWORD', KW)}". Must contain the English word {KW}.
  Recent CTAs (write a NEW one): {recent_ctas(brain)}"""
    else:
        sales = "- bridge and cta: return empty (this is a pure value post)."
    prompt = f"""You are the best Telugu Instagram carousel writer. Page {CFG['page']['handle']}.
Audience: {CFG['page']['audience']}
Language: {CFG['page']['language_style']}

Spelling: use the common Tenglish spellings people type on Instagram (cheyyi, tagginchu, vellu, avthadhi, untadhi).
Write {CFG['create']['drafts']} DIFFERENT drafts of one carousel on the topic: "{topic}"
Title style: {plan['title_style']}. Format: {fmt_desc(fmt)}
Rules:
{shape}
{sales}
- caption: 2-3 short Tenglish lines{' + "Comment ' + KW + '" line' if reel == 'B' else ' + ask to save and send to a friend'} + 5 hashtags.

Lessons from this page's real results (follow them):
{rules}

Safety (Instagram punishes scammy posts): no rupee amounts, no "earn X per day/month", no "100%",
no guarantees, no "easy money", no get-rich-quick promises. Never use: {CFG['banned_words']}
{('FIX THESE PROBLEMS FROM YOUR LAST TRY: ' + feedback) if feedback else ''}

Return JSON: {{"drafts": [ {SCHEMA[fmt]} ]}}"""
    res = gemini(prompt)
    drafts = res.get("drafts") if isinstance(res, dict) else res
    if isinstance(res, dict) and "items" in res:
        drafts = [res]
    return [d for d in (drafts or []) if isinstance(d, dict)]


def judge(brain, plan, drafts):
    if len(drafts) == 1:
        return drafts
    goal = f"'{KW}' comments AND shares" if plan["reel"] == "B" else "saves, shares and swipe-through"
    show = [{"n": i, **{k: v for k, v in d.items() if not k.startswith("photo") and k != "caption"}}
            for i, d in enumerate(drafts)]
    try:
        res = gemini(f"""You are a strict Instagram viral judge for a Telugu carousel page. Audience: {CFG['page']['audience']}.
Goal: {goal}. Score each draft 1-10 on: first-slide hook, relatability, swipe-worthiness, save/share value{', how natural the bridge + CTA feel' if plan['reel'] == 'B' else ''}.
Page lessons: {brain.get('playbook', []) + brain.get('market_rules', [])}
Drafts: {json.dumps(show, ensure_ascii=False)}
Return JSON: {{"ranking": [draft numbers, best first], "why": "one short line"}}""", temperature=0.2)
        order = [i for i in res.get("ranking", []) if isinstance(i, int) and 0 <= i < len(drafts)]
        order += [i for i in range(len(drafts)) if i not in order]
        print(f"  ⚖️ judge picked draft {order[0]}: {res.get('why', '')}")
        return [drafts[i] for i in order]
    except Exception as e:
        print("  judge unavailable, using first draft:", e)
        return drafts


def hook_powerup(brain, plan, c, reel, fmt):
    """Slide 1 decides everything: write 5 hooks, a judge picks the most scroll-stopping one."""
    if fmt == "pairs":
        now_hook = f"{c['items'][0]['problem']} / {c['items'][0]['action']}"
        shape = ('each hook = {"problem": "situation, (2-4 words, ends with comma)", "action": "simple action. (2-4 words)"} '
                 '- it replaces the FIRST pair, so the WHY reasons must still fit; keep the same action meaning')
    else:
        now_hook = c["title"]
        shape = 'each hook = {"title": "max 7 words, 1 key word in **double stars**"} - same topic and same items'
    try:
        res = gemini(f"""You are the best Instagram hook writer for a Telugu (Tenglish) carousel page. Audience: {CFG['page']['audience']}.
Carousel topic: {c.get('title')}. Current first slide: "{now_hook}".
Page lessons: {brain.get('playbook', []) + brain.get('market_rules', [])}
Write 5 different first-slide hooks that make a scrolling Telugu person STOP and SWIPE (curiosity, pain, relatable moment).
{shape}. Language: {CFG['page']['language_style']}
Then judge all 6 (5 new + current) and choose the strongest.
Return JSON: {{"hooks": [...], "best": index in hooks or -1 if current is best, "hook_type": "question/pain/relatable/shock/curiosity"}}""",
                     temperature=0.8)
        b = res.get("best", -1)
        c["hook_type"] = res.get("hook_type", "")
        if isinstance(b, int) and 0 <= b < len(res.get("hooks", [])):
            new = json.loads(json.dumps(c))
            h = res["hooks"][b]
            if fmt == "pairs":
                new["items"][0]["problem"], new["items"][0]["action"] = h["problem"], h["action"]
            else:
                new["title"] = h["title"]
            if not check(new, reel, fmt, brain):
                print(f"  🪝 stronger hook chosen: {h}")
                return new
    except Exception as e:
        print("  hook power-up skipped:", str(e)[:120])
    return c


# ================================================================== 3. QUALITY + SAFETY CHECK
SCAM = [r"₹\s*\d", r"\d+\s*(rs|rupees|k\b|lakh|lakhs|crore|వేలు|లక్ష)", r"100\s*%", r"per\s*day", r"roju\w*\s*\d{3,}",
        r"guarantee", r"easy\s*money", r"get\s*rich", r"overnight", r"ratrikki\s*ratre"]


def words(t):
    return len(re.sub(r"\*\*", "", t or "").split())


def all_text(c):
    out = [c.get("title", ""), c.get("cover_sub", ""), c.get("closing", ""), *(c.get("bridge") or []), c.get("cta") or ""]
    for it in c.get("items", []):
        out += [it.get("problem", ""), it.get("action", ""), *it.get("why", []), it.get("heading", ""),
                *it.get("bullets", []), it.get("tip", "")]
    return [x for x in out if x]


def fix_caption(c):
    cap = c.get("caption", "")
    tags = list(dict.fromkeys(re.findall(r"#\w+", cap)))
    body = re.sub(r"#\w+", "", cap).rstrip()
    c["caption"] = (body + "\n\n" + " ".join(tags[:CFG["create"]["max_hashtags"]])).strip()
    return c


def check(c, reel, fmt, brain=None):
    pr = []
    text = " ".join(all_text(c) + [c.get("caption", "")])
    for w in CFG["banned_words"]:
        if w.lower() in text.lower():
            pr.append(f"banned word used: {w}")
    for rx in SCAM:
        m = re.search(rx, text, re.I)
        if m:
            pr.append(f"scam-looking words '{m.group(0)}' (no money amounts, promises or guarantees)")
    items = c.get("items", [])
    if fmt == "pairs":
        if len(items) != CFG["pairs_items"]:
            pr.append(f"need exactly {CFG['pairs_items']} items, got {len(items)}")
        for it in items:
            if not (1 <= words(it.get("problem")) <= 5) or not (1 <= words(it.get("action")) <= 5):
                pr.append(f"problem/action must be 2-4 words: {it.get('problem')} / {it.get('action')}")
            if len(it.get("why", [])) != CFG["why_points"]:
                pr.append(f"why needs exactly {CFG['why_points']} reasons")
            for w in it.get("why", []):
                if words(w) > 11:
                    pr.append(f"why reason too long (max 9 words): {w}")
    else:
        if len(items) != CFG["list_items"]:
            pr.append(f"need exactly {CFG['list_items']} items, got {len(items)}")
        if words(c.get("title")) > 9 or not c.get("title"):
            pr.append("title missing or too long (max 7 words)")
        if not c.get("closing"):
            pr.append("closing line missing")
        for it in items:
            if words(it.get("heading")) > 8:
                pr.append(f"heading too long: {it.get('heading')}")
            if len(it.get("bullets", [])) != 3:
                pr.append("each item needs exactly 3 bullets")
            for b in it.get("bullets", []):
                if words(b) > 13:
                    pr.append(f"bullet too long (max 11 words): {b}")
            if words(it.get("tip")) > 11:
                pr.append(f"tip too long: {it.get('tip')}")
    if reel == "B":
        if len(c.get("bridge") or []) != 2:
            pr.append("bridge must be exactly 2 lines")
        if KW.upper() not in (c.get("cta") or "").upper():
            pr.append(f"CTA must contain {KW}")
        for old in (recent_ctas(brain) if brain else []):
            if difflib.SequenceMatcher(None, old, c.get("cta") or "").ratio() > 0.85:
                pr.append("CTA is the same as a recent one, write a new CTA")
                break
    return pr


# ================================================================== 4. PHOTOS (free, real)
def ai_pick(options, line, hook=False):
    """Gemini LOOKS at the photo options and picks the one that best fits the slide text."""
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
        res = gemini(f"""You pick photos for a dark, cinematic Telugu self-improvement Instagram carousel.
Slide text: "{line}"
{'This is the FIRST slide (the hook): pick the most emotional, scroll-stopping photo (a person/face/strong mood).' if hook else ''}
Look at the {len(ok)} photos (numbered 0 to {len(ok) - 1} in order). Pick the one that best matches the meaning and feeling
of the text, looks real (not cheesy stock), has no text/watermark/logo, and has calm space where white text can sit.
Return JSON: {{"best": number, "fits": true/false}}""", temperature=0.1, images=[thumbs[i] for i in ok])
        b = int(res.get("best", 0))
        return options[ok[b]] if 0 <= b < len(ok) else options[ok[0]]
    except Exception as e:
        print("  photo pick by AI skipped:", str(e)[:120])
        return options[ok[0]]


def get_photo(query, folder, name, brain, line="", hook=False):
    used = set(brain.setdefault("used_photos", []))
    opts = find_photos(query or "dark moody man", used, k=5 if hook else 4)
    pick = ai_pick(opts, line, hook) if line else (opts[0] if opts else None)
    if not pick:
        return None
    try:
        r = requests.get(pick[1], timeout=90)
        r.raise_for_status()
        f = folder / "photos" / f"{name}.jpg"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        photo_used(pick)
        brain["used_photos"] = (brain["used_photos"] + [pick[0]])[-3000:]  # same photo never used twice
        return f
    except Exception as e:
        print("  photo download failed:", e)
        return None


def photos_for(c, fmt, folder, brain):
    """Returns the photo file for every slide (None = dark background). AI matches photo to text."""
    def get(q, n, line, hook=False):
        return get_photo(q, folder, n, brain, line, hook)
    if fmt == "pairs":
        ph = []
        for i, it in enumerate(c["items"]):
            ph.append((get(it.get("photo_problem"), f"{i}a", it["problem"], hook=i == 0),
                       get(it.get("photo_action"), f"{i}b", it["action"], hook=i == 0)))
            ph.append(get(it.get("photo_why"), f"{i}w", "calm background for a list of reasons: " + it["problem"]))
    else:
        ph = [get(c.get("photo_cover"), "cover", c["title"].replace("**", ""), hook=True)]
        ph += [get(it.get("photo"), f"{i}", it["heading"].replace("**", "")) for i, it in enumerate(c["items"])]
    ph.append(get(c.get("photo_end"), "end", c.get("cta") or c.get("closing") or CFG["page"]["end_title"]))
    return ph


# ================================================================== 5. DESIGN (HTML -> JPG slides)
def esc(t):
    return html.escape(t or "")


def bold(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(t))


def under(t):
    return re.sub(r"\*\*(.+?)\*\*", r'<u>\1</u>', esc(t))


def kw(t):
    return re.sub(re.escape(KW), f'<span class="kw">{KW}</span>', esc(t), flags=re.I)


def img(p, extra=""):
    if not p:
        return f'<div class="ph empty {extra}"></div>'
    data = base64.b64encode(Path(p).read_bytes()).decode()
    return (f'<div class="ph {extra}" data-src="data:image/jpeg;base64,{data}" '
            f'style="background-image:url(data:image/jpeg;base64,{data})"></div>')


def font_uri(name):
    return "data:font/ttf;base64," + base64.b64encode((ROOT / "assets" / "fonts" / name).read_bytes()).decode()


CSS = None


def css():
    global CSS
    if CSS:
        return CSS
    t, dark = CFG["theme"], CFG["theme"]["photo_darkness"]
    CSS = f"""
@font-face{{font-family:Inter;src:url({font_uri('Inter.ttf')});font-weight:100 900}}
@font-face{{font-family:NotoTe;src:url({font_uri('NotoSansTelugu.ttf')})}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;background:#0b0b0c;overflow:hidden}}
body{{font-family:Inter,NotoTe,sans-serif;color:{t['text']};--s:1;position:relative;letter-spacing:-.5px}}
.ph{{position:absolute;left:0;right:0;background-size:cover;background-position:center;
     filter:brightness({dark}) contrast(1.08) saturate(.82)}}
.ph.empty{{background:radial-gradient(ellipse at 50% 35%,#3a3632 0%,#141312 60%,#0b0b0c 100%);filter:none}}
.full{{top:0;bottom:0}} .top{{top:0;height:{H // 2 - 2}px}} .bot{{top:{H // 2 + 2}px;bottom:0}}
.dim{{transform:scale(1.03)}}
.vig{{position:absolute;inset:0;background:radial-gradient(ellipse at center,rgba(0,0,0,0) 45%,rgba(0,0,0,.55) 100%)}}
.wm{{position:absolute;top:40px;left:0;right:0;text-align:center;font-size:24px;letter-spacing:1.5px;font-weight:600;opacity:.85}}
.num{{position:absolute;bottom:40px;left:0;right:0;text-align:center;font-size:24px;font-weight:600;opacity:.85}}
.sh{{text-shadow:0 2px 22px rgba(0,0,0,.75),0 1px 3px rgba(0,0,0,.6)}}
.fit{{position:absolute;overflow:hidden;display:flex;flex-direction:column}}
.half{{left:70px;right:70px;height:300px;justify-content:center;align-items:center;text-align:center}}
.half p{{font-size:calc(var(--s)*72px);font-weight:700;line-height:1.1}}
.swipe{{position:absolute;bottom:60px;right:60px;font-size:44px;opacity:.85}}
.why{{left:110px;right:110px;top:250px;bottom:200px;justify-content:center}}
.why h2{{font-size:calc(var(--s)*58px);font-weight:800;text-align:center;text-decoration:underline;
        text-underline-offset:10px;margin-bottom:calc(var(--s)*44px)}}
.why ol{{font-size:calc(var(--s)*39px);line-height:1.45;font-weight:400;padding-left:calc(var(--s)*52px)}}
.why li{{margin-bottom:calc(var(--s)*10px)}} .why b{{font-weight:800}}
.cover{{left:80px;right:80px;top:330px;bottom:330px;justify-content:center;align-items:center;text-align:center}}
.cover h1{{font-size:calc(var(--s)*118px);font-weight:800;line-height:1.02;letter-spacing:-3px}}
.cover h1 b{{font-weight:900}}
.cover .sub{{margin-top:calc(var(--s)*28px);font-size:calc(var(--s)*20px);letter-spacing:5px;font-weight:600;opacity:.85}}
.item{{left:96px;right:96px;top:200px;bottom:330px}}
.item .no{{font-size:calc(var(--s)*34px);font-weight:500;margin-bottom:calc(var(--s)*14px)}}
.item h2{{font-size:calc(var(--s)*66px);font-weight:800;line-height:1.08;margin-bottom:calc(var(--s)*40px)}}
.item u{{text-decoration-thickness:4px;text-underline-offset:8px}}
.item ul{{list-style:none;font-size:calc(var(--s)*36px);line-height:1.38}}
.item li{{position:relative;padding-left:38px;margin-bottom:calc(var(--s)*22px)}}
.item li:before{{content:"•";position:absolute;left:4px}}
.tip{{position:absolute;right:70px;bottom:150px;max-width:460px;padding:34px 46px;border:2.5px solid rgba(255,255,255,.92);
     border-radius:50%;text-align:center;font-size:28px;font-weight:700;line-height:1.25;transform:rotate(-3deg);
     background:rgba(0,0,0,.22)}}
.end{{left:90px;right:90px;top:260px;bottom:260px;justify-content:center;align-items:center;text-align:center}}
.end h1{{font-size:calc(var(--s)*74px);font-weight:800;line-height:1.12}}
.end .sub{{margin-top:18px;font-size:calc(var(--s)*24px);opacity:.75}}
.end .br{{font-size:calc(var(--s)*48px);font-weight:600;line-height:1.3;margin-bottom:calc(var(--s)*20px)}}
.end .cta{{margin-top:calc(var(--s)*40px);font-size:calc(var(--s)*58px);font-weight:800;line-height:1.18}}
.kw{{color:{t['keyword']}}}
.wm,.num,.fit,.tip,.swipe{{z-index:2}}
/* ---- layout templates (look of the brand stays: same fonts, white text, yellow keyword, dark photos) ---- */
body.L-center .item{{align-items:center;text-align:center;justify-content:center}}
body.L-center .item h2{{font-size:calc(var(--s)*78px)}}
body.L-center .item li{{padding-left:0}} body.L-center .item li:before{{display:none}}
body.L-center .tip{{right:50%;margin-right:-230px}}
body.L-bottom::after{{content:"";position:absolute;left:0;right:0;bottom:0;height:72%;z-index:1;
     background:linear-gradient(to bottom,rgba(0,0,0,0),rgba(0,0,0,.86) 55%)}}
body.L-bottom .item{{top:560px;bottom:130px;justify-content:flex-end}}
body.L-bottom .tip{{top:170px;bottom:auto;right:70px}}
body.L-bottom .cover{{top:560px;bottom:130px;align-items:flex-start;text-align:left;justify-content:flex-end}}
body.L-bottom .cover h1{{font-size:calc(var(--s)*104px)}}
body.L-bottom .end{{top:560px;bottom:130px;align-items:flex-start;text-align:left;justify-content:flex-end}}
body.L-band .half{{left:0;right:0;padding:0 70px;height:250px;background:rgba(0,0,0,.52);transform:translateY(25px)}}
body.L-band .half p{{font-size:calc(var(--s)*78px);font-weight:800}}
"""
    return CSS


FIT_JS = """async () => {
  await document.fonts.ready;
  // AUTO LIGHT BALANCE: bright photos get more dark, dark photos less -> every slide same mood
  for (const el of document.querySelectorAll('.ph[data-src]')) {
    const im = new Image(); im.src = el.dataset.src; await im.decode();
    const c = document.createElement('canvas'); c.width = c.height = 48;
    const x = c.getContext('2d'); x.drawImage(im, 0, 0, 48, 48);
    const d = x.getImageData(0, 0, 48, 48).data; let sum = 0;
    for (let i = 0; i < d.length; i += 4) sum += (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) / 255;
    const mean = Math.max(sum / (d.length / 4), 0.04);
    const dim = el.classList.contains('dim');
    const target = TARGET * (dim ? 0.62 : 1);
    const b = Math.min(Math.max(target / mean, 0.2), 1.0);
    el.style.filter = `brightness(${b.toFixed(3)}) contrast(1.08) saturate(${dim ? .75 : .82})` + (dim ? ' blur(1.5px)' : '');
  }
  const boxes = [...document.querySelectorAll('.fit')];
  const ok = () => boxes.every(b => b.scrollHeight <= b.clientHeight + 1 && b.scrollWidth <= b.clientWidth + 1);
  let s = 1;
  while (!ok() && s > 0.55) { s -= 0.03; document.body.style.setProperty('--s', s); }
  return {ok: ok(), scale: s};
}"""


def frame(inner, i, total, layout=""):
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css()}</style></head><body class="L-{layout}">{inner}'
            f'<div class="wm sh">{esc(CFG["page"]["watermark"])}</div><div class="num sh">{i}/{total}</div></body></html>')


def end_slide(c, reel, photo, fmt):
    if reel == "B":
        body = "".join(f'<p class="br">{esc(b)}</p>' for b in c["bridge"]) + f'<p class="cta">{kw(c["cta"])}</p>'
    elif fmt == "list":
        body = f'<h1>{esc(c["closing"])}</h1>'
    else:
        body = f'<h1>{esc(CFG["page"]["end_title"])}</h1><p class="sub">{esc(CFG["page"]["end_sub"])}</p>'
    return img(photo, "full dim") + '<div class="vig"></div>' + f'<div class="fit end sh">{body}</div>'


def slides_html(c, reel, fmt, ph, layout=""):
    out = []
    if fmt == "pairs":
        for k, it in enumerate(c["items"]):
            (pa, pb), pw = ph[2 * k], ph[2 * k + 1]
            out.append(img(pa, "top") + img(pb, "bot") +
                       f'<div class="fit half sh" style="top:{H // 4 - 150}px"><p>{esc(it["problem"])}</p></div>'
                       f'<div class="fit half sh" style="top:{3 * H // 4 - 150}px"><p>{esc(it["action"])}</p></div>'
                       + ('<div class="swipe sh">⟶</div>' if k == 0 else ""))
            lis = "".join(f"<li>{bold(w)}</li>" for w in it["why"])
            out.append(img(pw, "full dim") + '<div class="vig"></div>' +
                       f'<div class="fit why sh"><h2>WHY?</h2><ol>{lis}</ol></div>')
    else:
        out.append(img(ph[0], "full") + '<div class="vig"></div>' +
                   f'<div class="fit cover sh"><h1>{bold(c["title"])}</h1><p class="sub">{esc(c.get("cover_sub", ""))}</p></div>'
                   '<div class="swipe sh">⟶</div>')
        for k, it in enumerate(c["items"]):
            lis = "".join(f"<li>{esc(b)}</li>" for b in it["bullets"])
            out.append(img(ph[k + 1], "full dim") + '<div class="vig"></div>' +
                       f'<div class="fit item sh"><p class="no">({k + 1:03d})</p><h2>{under(it["heading"])}</h2><ul>{lis}</ul></div>'
                       f'<div class="tip sh">{esc(it["tip"])}</div>')
    out.append(end_slide(c, reel, ph[-1], fmt))
    return [frame(s, i + 1, len(out), layout) for i, s in enumerate(out)]


def render(pages, folder):
    from playwright.sync_api import sync_playwright
    files, worst = [], 1.0
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H})
        for i, h in enumerate(pages):
            f = folder / f"slide{i + 1:02d}.html"
            f.write_text(h, encoding="utf-8")
            pg.goto(f.as_uri())
            fit = pg.evaluate(FIT_JS.replace("TARGET", str(round(0.42 * CFG["theme"]["photo_darkness"], 3))))
            worst = min(worst, fit["scale"] if fit["ok"] else 0)
            out = folder / f"slide{i + 1:02d}.jpg"
            pg.screenshot(path=str(out), type="jpeg", quality=92)
            f.unlink()
            files.append(out)
        b.close()
    return files, worst


# ================================================================== 6. MAKE ONE CAROUSEL
def make_carousel(brain, plan, content=None, photos=None):
    reel, fmt = plan["reel"], plan["format"]
    layout = (plan.get("layout") or ("pairs-split" if fmt == "pairs" else "list-classic")).split("-", 1)[1]
    if photos is None and not photo_keys_ready():
        raise RuntimeError("No photo key found. Add the PIXABAY_API_KEY secret in GitHub (Settings → Secrets → Actions).")
    topic = content["topic"] if content else pick_topic(brain, plan)
    print(f"🎯 Carousel {reel} ({fmt}) | topic: {topic}")
    stamp = now().strftime("%Y%m%d-%H%M") + reel
    folder = POSTS / stamp
    folder.mkdir(parents=True, exist_ok=True)

    feedback, c = "", None
    for attempt in range(3):
        drafts = [dict(content)] if content else write(brain, plan, topic, feedback)
        good, problems = [], []
        for d in drafts:
            fix_caption(d)
            p = check(d, reel, fmt, brain)
            (problems.extend(p) if p else good.append(d))
        if content and problems:
            raise RuntimeError(f"Test content failed: {problems}")
        print(f"  {len(good)}/{len(drafts)} drafts passed the quality + safety check")
        if good:
            c = judge(brain, plan, good)[0]
            if not content:
                c = hook_powerup(brain, plan, c, reel, fmt)
            break
        feedback = "; ".join(dict.fromkeys(problems))[:1500]
        print(f"  no draft was good enough ({feedback[:300]}), rewriting...")
    if not c:
        raise RuntimeError("Could not write a carousel that passes quality check: " + feedback)

    ph = photos if photos is not None else photos_for(c, fmt, folder, brain)
    files, scale = render(slides_html(c, reel, fmt, ph, layout), folder)
    if scale < 0.6:
        print("  ⚠️ some text was very long and got small")

    labels = {"format": fmt, "layout": plan.get("layout") or ("pairs-split" if fmt == "pairs" else "list-classic"),
              "topic_category": plan["topic_category"], "title_style": plan["title_style"],
              "hook_type": c.get("hook_type") or "unknown"}
    if reel == "B":
        labels.update(bridge_type=plan["bridge_type"], cta_type=plan["cta_type"])
    elif plan.get("engage"):
        labels["engage"] = plan["engage"]
        c["caption"] = boost.add_line(c["caption"], plan["engage"], CFG["page"]["handle"])
    entry = {"id": stamp, "reel": reel, "topic": topic, "title": c.get("title", ""),
             "slides_text": all_text(c), "bridge": c.get("bridge") if reel == "B" else None,
             "cta": c.get("cta") if reel == "B" else None, "caption": c["caption"], "labels": labels,
             "slides": [f.name for f in files], "why": {k: v for k, v in plan.items() if k.startswith("why_")},
             "made_on": now().strftime("%Y-%m-%d"), "folder": folder.relative_to(REPO).as_posix(), "published": False}
    if photos is None:
        import shutil
        shutil.rmtree(folder / "photos", ignore_errors=True)  # keep repo small, slides already have the photos
    brain["posts"].append(entry)
    print(f"✅ Made {len(files)} slides in {folder} (text scale {scale:.2f})")
    return entry

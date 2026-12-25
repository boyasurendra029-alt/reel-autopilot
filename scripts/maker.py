"""THE MAKER: unique topic -> Telugu text -> quality check -> 9:16 image (safe zones) -> 5 second video."""
import base64, difflib, html, json, random, re, subprocess
from pathlib import Path

import sys
from common import CFG, EMB_FILE, POSTS, ROOT, char_catalog, cosine, embed, gemini, music_tracks, now

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "insights" / "scripts"))
import boost  # noqa: E402

W, H = 1080, 1920


# ------------------------------------------------------------------ 1. NEVER-REPEAT TOPIC
def used_topics(brain):
    return [p["topic"] for p in brain["posts"]]


def is_new(topic, vec, old_vecs, old_topics):
    limit = CFG["brain"]["topic_similarity_limit"]
    if vec is not None and old_vecs:
        return max(cosine(vec, v) for v in old_vecs) < limit
    return all(difflib.SequenceMatcher(None, topic.lower(), t.lower()).ratio() < 0.6 for t in old_topics)


def pick_topic(brain, category, avoid_today=()):
    old_topics = used_topics(brain) + list(avoid_today)
    vectors = json.loads(EMB_FILE.read_text()) if EMB_FILE.exists() else {}
    for attempt in range(3):
        res = gemini(f"""Give 15 fresh, highly viral Instagram reel topic ideas for a Telugu page.
Audience: {CFG['page']['audience']}.
Topic family: {category}.
This page's biggest reels (copy the FORMULA, never the words): {CFG.get('winners', [])}
Ideas must stay inside the topic family above (psychology of OTHER PEOPLE: signs of liking, catching lies and reading people, what people really mean): things a viewer can notice in a person today.
NEVER about money, income, salary, side hustles, business or earning. Clean and respectful: nothing sexual.
Write each topic as one short line in Tenglish (roman letters).
Do NOT repeat or rephrase any of these already-used topics or old viral reels: {old_topics[-120:] + CFG.get('winners', [])}
Return JSON: {{"topics": ["..."]}}""")
        cands = [t.strip() for t in res.get("topics", []) if t.strip()]
        vecs = embed(cands) if cands else None
        old_vecs = [vectors[t] for t in old_topics if t in vectors]
        for i, t in enumerate(cands):
            v = vecs[i] if vecs else None
            if is_new(t, v, old_vecs, old_topics):
                if v is not None:
                    vectors[t] = v
                    EMB_FILE.parent.mkdir(exist_ok=True)
                    EMB_FILE.write_text(json.dumps(vectors))
                return t
        print(f"  all candidate topics were too similar to old ones, asking again ({attempt + 1})")
    raise RuntimeError("Could not find a brand-new topic")


# ------------------------------------------------------------------ 2. WRITE
def poses(style=None):
    cat = char_catalog()
    return sorted((cat.get(style) or next(iter(cat.values()), {})).keys())


# ------------------------------------------------------------------ 2a. NEVER-REPEAT ENGINE (titles, key phrases, whole points)
KEY_RX = re.compile(r"\*\*(.+?)\*\*")


def norm(t):
    t = re.sub(r"\*\*", "", t or "").lower()
    return re.sub(r"[\s\.,!?:;'\"“”‘’()\-–—|/]+", " ", t).strip()


def sim(a, b):
    sm = difflib.SequenceMatcher(None, a, b)
    return sm.ratio() if sm.real_quick_ratio() > 0.5 and sm.quick_ratio() > 0.5 else 0.0


def keys_of(points):
    return [norm(k) for p in points for k in KEY_RX.findall(p) if norm(k)]


def past(brain, field, last=400):
    return [x for p in brain["posts"][-last:] for x in (p.get(field) or [])]


def used_keys(brain, last=300):
    return keys_of(past(brain, "points", last))


def recent_titles(brain, k=40):
    return [norm(p.get("title", "")) for p in brain["posts"][-k:] if p.get("title")]


def repeat_problems(c, brain):
    """Hard stop for repeated content: same title, same key phrase, same idea, same opening words."""
    out = []
    if not brain or not brain.get("posts"):
        return out
    t = norm(c.get("title", ""))
    olds = [norm(p.get("title", "")) for p in brain["posts"] if p.get("title")]
    if any(sim(t, o) >= 0.6 for o in olds):
        out.append("title is too similar to an old title: write a completely different hook")
    first2 = " ".join(t.split()[:2])
    if first2 and any(" ".join(o.split()[:2]) == first2 for o in olds[-12:]):
        out.append("title opens with the same first words as a recent title: start with different words")
    oldk, newk = used_keys(brain), keys_of(c.get("points", []))
    exact = [k for k in newk if any(sim(k, o) >= 0.9 for o in oldk)]
    near = [k for k in newk if any(sim(k, o) >= 0.75 for o in oldk)]
    if exact or len(near) >= 2:
        out.append("these highlighted key phrases were already used in old reels, use new ideas: " + ", ".join((exact or near)[:4]))
    oldp = [norm(x) for x in past(brain, "points", 250)]
    same = [p for p in c.get("points", []) if any(sim(norm(p), o) >= 0.68 for o in oldp)]
    if same:
        out.append("these points repeat an old idea, write different ones: " + " | ".join(same[:2]))
    firsts = [norm(p).split()[0] for p in c.get("points", []) if norm(p).split()]
    if firsts and max(firsts.count(w) for w in set(firsts)) >= 3:
        out.append("3 or more points start with the same word: vary how points begin")
    return out


def avoid_block(brain):
    keys = list(dict.fromkeys(used_keys(brain, 120)))[-70:]
    titles = [p.get("title", "").replace("**", "") for p in brain["posts"][-25:]]
    if not keys and not titles:
        return ""
    return (f"\nNEVER REPEAT (the page must feel fresh every day):\n- old key phrases, do not reuse or rephrase: {keys}\n"
            f"- old titles, the new hook must be clearly different: {titles}\n"
            "- use a NEW gesture / sign / sentence / habit in every point, never one that was used before.")


def write_best(brain, plan, topic, feedback=""):
    """Brain power: write several different drafts, throw out repeats and rule-breakers,
    then let an AI judge pick the draft most likely to go viral (hook, specific, new, shareable)."""
    k = int(CFG["brain"].get("drafts", 3))
    drafts, valid = [], []
    for i in range(k):
        try:
            d = write(brain, plan, topic, feedback)
        except Exception as e:
            print(f"  draft {i + 1} failed: {e}")
            continue
        drafts.append(d)
        if not check(d, plan["reel"], plan.get("n"), brain):
            valid.append(d)
    if not valid:
        return drafts[0] if drafts else write(brain, plan, topic, feedback)
    if len(valid) == 1:
        return valid[0]
    try:
        view = [{"i": i, "title": d["title"], "points": d["points"]} for i, d in enumerate(valid)]
        res = gemini(f"""You are the harshest viral Instagram reel judge for a Telugu psychology page.
The page's biggest reels (the winning formula): {CFG.get('winners', [])}
Score each draft 1-10 on: hook (would a stranger stop scrolling in the first 2 seconds? short question or secret power?), specific (observable, testable today, not vague),
fresh (nothing generic or already common), shareable (would he send it to a friend or save it?), loop (is the LAST point the most surprising so people re-read?). Give 0 for loop if ANY point is cut off or has no meaning.
Drafts: {json.dumps(view, ensure_ascii=False)}
Return JSON: {{"scores": [{{"i": 0, "hook": 0, "specific": 0, "fresh": 0, "shareable": 0, "loop": 0}}]}}""", temperature=0.2)
        tot = {x["i"]: sum(x.get(m, 0) for m in ("hook", "specific", "fresh", "shareable", "loop")) for x in res.get("scores", [])
               if isinstance(x.get("i"), int) and 0 <= x["i"] < len(valid)}
        if tot:
            best = max(tot, key=tot.get)
            print(f"  ⚖️ judge: {len(valid)} valid drafts, draft {best + 1} wins ({tot[best]}/50)")
            return valid[best]
    except Exception as e:
        print("  judge skipped:", e)
    return valid[0]


def write(brain, plan, topic, feedback=""):
    reel, kw, n = plan["reel"], CFG["cta_keyword"], plan.get("n") or pts_range(plan["reel"])[0]
    seed = "\n".join(f"- {r}" for r in CFG.get("seed_rules", []))
    learned = "\n".join(f"- {r}" for r in brain.get("playbook", []) + brain.get("market_rules", []))
    rules = ("BRAND LOCK: the lessons below change only the WORDS, hook, order and number of ideas. Layout, colours, fonts, photo style and watermark are fixed by the system - never mention or ask for them.\n"
             "PROVEN FORMULA from this page's own viral reels (these OVERRIDE any learned lesson that disagrees):\n" + seed +
             "\nThe page's biggest reels (copy the formula, not the words):\n" + "\n".join(f"- {w}" for w in CFG.get("winners", [])) +
             f"\nNEVER write like these weak old reels: {CFG.get('weak_examples', '')}" +
             ("\n\nOther lessons learned from results:\n" + learned if learned else ""))
    sales = ""
    if reel == "B":
        sales = f"""
After the {n} points write the BRIDGE (exactly 2 short lines) and the CTA (1 line).
- Bridge style: {plan['bridge_type']}
- The bridge connects the content to: {CFG['product_hint']}.
- The bridge MUST make the viewer think about the BENEFIT OF EARNING MONEY (more income, a second income, respect, freedom, a better life for the family).
  It is about earning, NOT about studying or learning. Say the earning benefit clearly (సంపాదన / ఇన్‌కమ్ / ఫోన్ తో సంపాదించడం). NEVER name the skill.
  No exact rupee amounts, no "lakhs per month", no guarantee, no promise of results.
- CTA style: {plan['cta_type'].replace('KEYWORD', kw)}
- The CTA line must contain the English word {kw}. No price. No income promises."""
    prompt = f"""You are the best Telugu Instagram reel writer. Page {CFG['page']['handle']}.
Audience: {CFG['page']['audience']}
Language: {CFG['page']['language_style']}

Write ONE text-image reel on the topic: "{topic}"
Title style: {plan['title_style']}

Structure:
- TITLE = THE HOOK (the first 2 seconds decide everything): a short question or a secret power, MAX 6 words, readable in ONE second, so it fits on two big lines.
  Wrap the 1-2 most powerful words in **double stars** (they become red).
- {n} POINTS: each point is ONE COMPLETE sentence of 9-14 words with TWO halves: [what you notice in the person] + [what it MEANS]. It must end with a full stop.
  GOOD: "మాట్లాడేటప్పుడు వాళ్ళ **కనుపాపలు పెద్దవైతే** వాళ్ళకి నువ్వంటే ఇష్టం ఉందని అర్థం."
  BAD (no meaning, cut off, ends as a noun): "రేపు మాట్లాడతా అన్నప్పుడు ఆన్‌లైన్‌లోకి రాకపోవడం"
  Never end a point with a noun or an "-డం / -టం" word. End with a verb (అర్థం / ఉంటారు / చేస్తారు / ఉంది). Something the viewer can notice today
  (a gesture, a sentence, a habit, a sign). Wrap the key phrase (2-4 words) of EVERY point in **double stars** (it becomes red).
  The title must never contain the letters N or X: write the real number or a real word.
  Never write about money, income, salary, business or earning in the points.
  LOOP RULE: the LAST point (number {n}) must be the most surprising, most useful sign of all, so people watch again to re-read it.
  Never end with a weak summary.{sales}
- pose: pick the character picture whose emotion best matches this reel, from {poses(plan.get('char_style')) or ["none"]}
- caption: 2-3 short Telugu lines. One line MUST tell people to send it to a friend or save it (ex: "ఈ రీల్ ని ఈ విషయం తెలుసుకోవాల్సిన ఫ్రెండ్ కి షేర్ చెయ్ 👇" and "సేవ్ చేసుకో"){' + a "Comment ' + kw + '" line' if reel == 'B' else ''} + 6 hashtags.
- pinned_comment: ONE short Telugu line that will be pinned as the first comment. A question that makes people answer (ex: "నీకు ఇందులో ఏది జరిగింది? కామెంట్ చెయ్ 👇").

Lessons the brain learned from this page's real results (follow them):
{rules}

Never use these words: {CFG['banned_words']}
{avoid_block(brain)}
{('FIX THESE PROBLEMS FROM YOUR LAST TRY: ' + feedback) if feedback else ''}

Return JSON: {{"title": "...", "points": ["..."], "bridge": ["...", "..."], "cta": "...", "caption": "...", "pinned_comment": "...", "pose": "..."}}
(bridge and cta only for this reel type: {'yes' if reel == 'B' else 'no, return empty'})"""
    return gemini(prompt)


# ------------------------------------------------------------------ 3. QUALITY CHECK
def pts_range(reel):
    v = CFG["reels"][reel]["points"]
    return (v[0], v[-1]) if isinstance(v, (list, tuple)) else (v, v)


def check(c, reel, n=None, brain=None):
    problems = []
    lo_n, hi_n = pts_range(reel)
    n = n or hi_n
    text = " ".join([c.get("title", ""), *c.get("points", []), *(c.get("bridge") or []),
                     c.get("cta") or "", c.get("caption", "")]).lower()
    for w in CFG["banned_words"]:
        if w.lower() in text:
            problems.append(f"banned word used: {w}")
    if len(c.get("title", "").split()) > 7:
        problems.append("title too long: it must be readable in ONE second (max 6 words)")
    if re.search(r"(?<![A-Za-z])[NXnx](?![A-Za-z])", c.get("title", "")):
        problems.append("title contains the letter N or X: write the real number or a real word")
    if "**" not in c.get("title", ""):
        problems.append("title has no **highlighted** word")
    pts = c.get("points", [])
    if len(pts) != n:
        problems.append(f"need exactly {n} points, got {len(pts)}")
    for p in pts:
        plain = p.replace("**", "").strip()
        if len(p.split()) > 16:
            problems.append(f"point too long (max 14 words): {p}")
        if len(p.split()) < 7:
            problems.append(f"point too short and incomplete (needs: what you notice + what it means, 9-14 words): {p}")
        if not re.search(r"[.!?…]$", plain):
            problems.append(f"point must be a complete sentence ending with a full stop: {p}")
        if re.search(r"(డం|టం|వడం|యడం|కపోవడం)[.!?\s]*$", plain):
            problems.append(f"point ends as a noun with no meaning, end with a verb (అర్థం / ఉంటారు / చేస్తారు): {p}")
        if "**" not in p:
            problems.append(f"point has no **highlighted** key phrase: {p}")
    money_rx = r"₹|రూపాయ|\bRs\.?\s*\d|salary|సాలరీ|జీతం|income|ఆదాయం|సంపాదన|earn"
    if reel == "A" and re.search(money_rx, text, re.I):
        problems.append("no money / salary / income / rupee talk: write about people psychology instead")
    if reel == "B" and re.search(money_rx, " ".join([c.get("title", ""), *c.get("points", [])]), re.I):
        problems.append("title and points must be pure psychology: money / earning talk belongs ONLY in the bridge")
    if reel == "B" and re.search(r"₹\s*\d|\d\s*(లక్ష|lakh|వేలు|thousand|k\b)|per month|నెలకు|రోజుకు\s*\d+\s*(వేల|₹)", " ".join([*(c.get("bridge") or []), c.get("cta") or ""]), re.I):
        problems.append("no exact income amounts or promises in the bridge")
    if reel == "B":
        if len(c.get("bridge") or []) != 2:
            problems.append("bridge must be exactly 2 lines")
        if CFG["cta_keyword"].upper() not in (c.get("cta") or "").upper():
            problems.append(f"CTA must contain {CFG['cta_keyword']}")
    if not re.search(r"షేర్|సేవ్|ఫ్రెండ్|స్నేహితు|share|save|send|పంపు", c.get("caption", ""), re.I):
        problems.append("caption needs one line telling people to send this to a friend / save it")
    if len((c.get("pinned_comment") or "").strip()) < 8:
        problems.append("pinned_comment is missing (a short question that makes people comment)")
    if not re.search(r"[ఀ-౿]", c.get("title", "")):
        problems.append("title must be in Telugu script")
    if brain is not None:
        problems += repeat_problems(c, brain)
    return problems


# ------------------------------------------------------------------ 4. DESIGN (HTML -> JPG)
def rich(t):
    return re.sub(r"\*\*(.+?)\*\*", r'<span class="hl">\1</span>', html.escape(t or ""))


def char_uri(pose, style=None):
    cat = char_catalog()
    files = cat.get(style) or (next(iter(cat.values())) if cat else {})
    if not files:
        return None
    f = files.get(pose) or random.choice(list(files.values()))
    return "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()


PLACES = {"top-right": (0.0, "r"), "top-left": (0.0, "l"), "middle-right": (0.5, "r"),
          "middle-left": (0.5, "l"), "bottom-right": (1.0, "r"), "bottom-left": (1.0, "l")}
SIZES = {"large": 0.68, "medium": 0.56, "small": 0.44}


def page_html(c, reel):
    t, sz = CFG["theme"], CFG["safe_zone"]
    fonts = (ROOT / "assets" / "fonts").as_uri()
    items = [f'<div class="pt"><span class="n">{i}.</span><span>{rich(p)}</span></div>'
             for i, p in enumerate(c["points"], 1)]
    if reel == "B":
        kw = CFG["cta_keyword"]
        items += [f'<p class="br">{rich(b)}</p>' for b in c["bridge"]]
        cta = re.sub(rf"[\"'“”‘’]*{re.escape(kw)}[\"'“”‘’]*", f'<b class="kw">{kw}</b>',
                     rich(c["cta"]).replace("&quot;", '"').replace("&#x27;", "'"), flags=re.I)
        items.append(f'<div class="cta">{cta}</div>')
    uri = char_uri(c.get("pose"), c.get("char_style"))
    v, side = PLACES.get(c.get("char_place"), (1.0, "r"))
    sizes = list(SIZES)
    start = sizes.index(c.get("char_size", "medium")) if c.get("char_size") in SIZES else 1
    fracs = [SIZES[k] for k in sizes[start:]]
    fl = "right" if side == "r" else "left"
    char = ""
    # right side: text hugs the body shape (natural). left side: straight text edge (clean)
    shape = f"shape-outside:url({uri});shape-image-threshold:.45;shape-margin:22px;" if side == "r" else ""
    if uri:
        char = (f'<div id="sp" style="float:{fl};width:0;height:0"></div>'
                f'<img id="ch" src="{uri}" style="float:{fl};clear:{fl};{shape}'
                f'margin-{"left" if side == "r" else "right"}:{18 if side == "r" else 30}px">')
    poster = c.get("layout") == "poster" and uri
    if poster:      # viral 8.7M style: big character on top-centre, title under it, then the points
        char = ""
    pimg = f'<img id="pc" src="{uri}">' if poster else ""
    body = char + "".join(items)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:Rama;src:url('{fonts}/Ramabhadra.ttf')}}
@font-face{{font-family:Noto;src:url('{fonts}/NotoSansTelugu.ttf');font-weight:100 900}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:{t['background']};color:{t['text']};font-family:Noto,sans-serif}}
:root{{--s:1}}
#box{{position:absolute;top:{sz['top'] + 16}px;left:60px;right:{sz['right']}px;bottom:{sz['bottom'] + 16}px;
      display:flex;flex-direction:column}}
h1{{text-align:center;font-family:Rama;font-size:calc(128px*var(--s));line-height:1.25;font-weight:400;padding:0 6px;
    text-shadow:0 0 1px {t['text']}}}
.line{{width:calc(220px*var(--s));height:calc(8px*var(--s));background:{t['accent']};border-radius:8px;margin:calc(22px*var(--s)) auto 0;flex-shrink:0}}
.hl{{color:{t['highlight']}}}
#body{{margin-top:calc(36px*var(--s));flex:1 1 0;min-height:0}}
#ch{{display:block;filter:drop-shadow(0 8px 16px rgba(70,48,28,.16)) sepia(.06)}}
.pt{{display:flex;gap:16px;font-size:calc(48px*var(--s));font-weight:700;line-height:1.42;margin-bottom:calc(26px*var(--s))}}
.pt>span:last-child{{display:block}}
.n{{color:{t['accent']};font-family:Rama;min-width:1.2em;flex-shrink:0}}
.br{{font-size:calc(48px*var(--s));font-weight:700;line-height:1.45;margin-bottom:calc(14px*var(--s))}}
.cta{{margin-top:calc(16px*var(--s));color:{t['accent']};font-family:Rama;font-size:calc(58px*var(--s));line-height:1.35}}
.kw{{font-family:sans-serif;font-weight:900;color:{t['accent']}}}
#box.L-statement h1{{font-size:calc(176px*var(--s));line-height:1.18}}
#box.L-statement .line{{width:calc(300px*var(--s))}}
#box.L-statement .pt,#box.L-statement .br{{justify-content:center;text-align:center}}
#box.L-statement .n{{display:none}}
#box.L-statement .pt{{font-size:calc(52px*var(--s))}}
#box.L-bignum .n{{font-size:calc(104px*var(--s));line-height:.95;min-width:1.05em}}
#box.L-bignum .pt{{font-size:calc(44px*var(--s));align-items:flex-start;gap:20px;margin-bottom:calc(30px*var(--s))}}
#box.L-bignum h1{{font-size:calc(112px*var(--s))}}
#pc{{display:block;height:calc(420px*var(--s));width:auto;max-width:55%;object-fit:contain;margin:0 auto calc(8px*var(--s));flex-shrink:0;filter:drop-shadow(0 8px 16px rgba(70,48,28,.16)) sepia(.06)}}
#box.L-poster h1{{font-size:calc(116px*var(--s));line-height:1.2}}
#box.L-poster .pt{{font-size:calc(50px*var(--s));margin-bottom:calc(22px*var(--s))}}
#box.L-tag h1{{align-self:center;background:#FFD84D;border-radius:16px;padding:calc(10px*var(--s)) calc(34px*var(--s));font-size:calc(112px*var(--s));line-height:1.25;text-shadow:none}}
#box.L-tag .line{{display:none}}
#box.L-tag #body{{margin-top:calc(34px*var(--s))}}
.handle{{padding-top:14px;font-size:30px;font-weight:700;color:{t['text']};text-align:{"left" if side == "r" else "right"};position:relative;z-index:2}}
</style></head><body><div id="box" class="L-{c.get('layout') or 'classic'}">
{pimg}<h1>{rich(c['title'])}</h1><div class="line"></div>
<div id="body">{body}</div>
<div class="handle">{html.escape(CFG['page']['handle'])}</div>
</div><script>
const box=document.getElementById('box'), bd=document.getElementById('body');
const ch=document.getElementById('ch'), sp=document.getElementById('sp');
const V={v}, FR={fracs}, BLEED=0.10;
const texts=[...document.querySelectorAll('h1,.pt,.br,.cta')];
function setS(x){{document.documentElement.style.setProperty('--s',x)}}
function place(fr){{
  if(!ch) return;
  const bh=bd.clientHeight, bw=bd.clientWidth;
  let h=fr*bh; const ar=ch.naturalWidth/ch.naturalHeight;
  if(ar>0.75){{                                      // CLOSE-UP picture (face / head+shoulders): size by width, bigger share
    let w=fr*0.74*bw; if(w>0.54*bw) w=0.54*bw; h=w/ar; if(h>0.62*bh) h=0.62*bh;
  }} else if(h*ar>0.45*bw) h=0.45*bw/ar;           // full body: never take more than 45% of the width
  ch.style.height=h+'px'; ch.style.width=(h*ar)+'px';
  const bleed=V===1?h*BLEED:0;                     // bottom poses step slightly out of the frame
  sp.style.height=Math.max(0,(bh-h)*V+bleed)+'px';
}}
function fits(){{
  const bb=bd.getBoundingClientRect().bottom+1, xb=box.getBoundingClientRect().bottom+1;
  if(texts.some(e=>e.getBoundingClientRect().bottom>bb)) return false;
  const hd=document.querySelector('.handle').getBoundingClientRect();
  if(hd.bottom>xb) return false;
  if(ch){{ const c=ch.getBoundingClientRect();     // text must never touch the character box edge zone
    for(const e of texts){{ const r=e.getBoundingClientRect();
      if(e.tagName==='H1' && r.bottom>c.top && r.top<c.bottom) return false; }} }}
  return true;
}}
async function run(){{
  await document.fonts.ready;
  if(ch && !ch.complete) await new Promise(r=>ch.onload=r);
  for(let i=0;i<FR.length;i++){{
    let s=1.5; setS(s); place(FR[i]);
    while(!fits()&&s>0.6){{s-=0.02;setS(s);place(FR[i])}}
    if(fits() && (s>=0.8 || i===FR.length-1)){{ window.FIT={{ok:true,scale:s,size:i}}; return; }}
  }}
  window.FIT={{ok:fits(),scale:0.6,size:FR.length-1}};
}}
run();
</script></body></html>"""


def render_image(c, reel, out):
    from playwright.sync_api import sync_playwright
    tmp = out.with_suffix(".html")
    tmp.write_text(page_html(c, reel), encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.goto(tmp.as_uri())
        pg.wait_for_function("window.FIT !== undefined")
        pg.wait_for_timeout(300)
        fit = pg.evaluate("window.FIT")
        pg.screenshot(path=str(out), type="jpeg", quality=93)
        b.close()
    tmp.unlink()
    return fit


# ------------------------------------------------------------------ 5. VIDEO (5 seconds)
def make_video(img, out, mood=None, track_name=None):
    secs = CFG["video_seconds"]
    music = music_tracks(mood)
    track = next((t for t in music if t.name == track_name), None) or (random.choice(music) if music else None)
    cmd = ["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(img)]
    if track:
        try:      # every reel plays a DIFFERENT part of the song (never the same first 5 seconds)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(track)],
                                       capture_output=True, text=True).stdout.strip() or 0)
        except Exception:
            dur = 0
        start = round(random.uniform(0, max(0.0, dur - secs - 1)), 1) if dur > secs + 2 else 0
        loud = CFG.get("music_loudness", -16)
        cmd += ["-stream_loop", "-1", "-ss", str(start), "-i", str(track)]
        af = f"loudnorm=I={loud}:TP=-1.5:LRA=9,afade=t=in:d=0.25,afade=t=out:st={secs - 0.6}:d=0.6"
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        af = "anull"
    cmd += ["-t", str(secs), "-map", "0:v", "-map", "1:a", "-vf", f"scale={W}:{H},format=yuv420p",
            "-af", af, "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", "-shortest", str(out)]
    subprocess.run(cmd, check=True, capture_output=True)
    return track.name if track else None


# ------------------------------------------------------------------ MAKE ONE REEL
def make_reel(brain, plan, content=None):
    reel = plan["reel"]
    today_topics = [p["topic"] for p in brain["posts"] if p.get("made_on") == now().strftime("%Y-%m-%d")]
    topic = content["topic"] if content else pick_topic(brain, plan["topic_category"], today_topics)
    print(f"🎯 Reel {reel} | topic: {topic}")

    stamp = now().strftime("%Y%m%d-%H%M") + reel
    folder = POSTS / stamp
    folder.mkdir(parents=True, exist_ok=True)

    last = next((p["labels"] for p in reversed(brain["posts"])), {})
    place = random.choice([k for k in PLACES if k != last.get("char_place")])
    size = random.choice([k for k in SIZES if k != last.get("char_size")])

    feedback = ""
    for attempt in range(4):
        c = content or write_best(brain, plan, topic, feedback)
        c["layout"] = plan.get("layout") or "classic"
        c["char_style"] = plan.get("char_style") or ("full" if "full" in char_catalog() else next(iter(char_catalog()), None))
        opts = poses(c["char_style"])
        recent_poses = [p["labels"].get("pose") for p in brain["posts"][-3:]]
        if opts and (c.get("pose") not in opts or (c.get("pose") in recent_poses and len(opts) > len(recent_poses))):
            c["pose"] = random.choice([x for x in opts if x not in recent_poses] or opts)   # never the same picture 2 reels in a row
        c.setdefault("char_place", place)
        c.setdefault("char_size", size)
        problems = check(c, reel, plan.get("n"), None if content else brain)
        if not problems:
            fit = render_image(c, reel, folder / "reel.jpg")
            if fit["ok"]:
                break
            problems = ["text too long, does not fit the safe area. Make title and points shorter."]
        if content:
            raise RuntimeError(f"Test content failed: {problems}")
        feedback = "; ".join(problems)
        print(f"  quality check failed ({feedback}), rewriting...")
    else:
        raise RuntimeError("Could not write a reel that passes quality check: " + feedback)

    track = make_video(folder / "reel.jpg", folder / "reel.mp4", plan.get("music_mood"), plan.get("music_track"))
    labels = {"topic_category": plan["topic_category"], "title_style": plan["title_style"], "n_points": len(c["points"]),
              "layout": c["layout"], **({"music_mood": plan["music_mood"]} if plan.get("music_mood") else {}),
              "pose": c.get("pose"), "char_style": c.get("char_style"), "char_place": c["char_place"],
              **({"music_track": track} if track else {}),
              "char_size": list(SIZES)[min(len(SIZES) - 1, list(SIZES).index(c["char_size"]) + fit.get("size", 0))]}
    if reel == "B":
        labels.update(bridge_type=plan["bridge_type"], cta_type=plan["cta_type"])
    entry = {"id": stamp, "reel": reel, "topic": topic, "title": c["title"], "points": c["points"],
             "bridge": c.get("bridge") if reel == "B" else None, "cta": c.get("cta") if reel == "B" else None,
             "caption": c["caption"], "pinned_comment": (c.get("pinned_comment") or "").strip(), "labels": labels, "music": track or "silent",
             "why": {k: v for k, v in plan.items() if k.startswith("why_")},
             "made_on": now().strftime("%Y-%m-%d"), "folder": f"posts/{stamp}", "published": False}
    brain["posts"].append(entry)
    print(f"✅ Made {folder} (text scale {fit['scale']:.2f})")
    return entry

"""TELEGRAM REMOTE CONTROL: type commands to your bot, the autopilot obeys.

  /sales off        sales posts OFF (every B post becomes a pure-value post)
  /sales off 14     sales OFF for 14 days, then turns ON by itself
  /sales on         sales posts ON (B posts = value + bridge + START)
  /carousel on|off  carousel posts OFF (nothing is made or posted) or ON again. Default: OFF
  /add name1 name2      add competitor pages in YOUR niche
  /addformula name      add viral pages from ANOTHER niche (formula donors)
  /remove name          remove a page from both lists
  /pages                show all pages
  /goal viral|followers|sales|balanced   tell the brain what to optimise for
  /ytadd handle1 handle2   add competitor YouTube channels (for the YouTube brain)
  /ytremove handle         remove a YouTube competitor
  /ytpages                 show YouTube competitors
  /ytgoal views|likes|subs|balanced   what the YouTube brain should maximise
  /pause            stop ALL posting (posts are still made but nothing is sent)
  /resume           start again
  /status           show current settings
  /help             show this list

Runs every 10 minutes (control.yml) AND right before each reel/carousel is made.
Only YOUR chat (TELEGRAM_CHAT_ID) can control it.
"""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

FILE = Path(__file__).resolve().parent.parent / "data" / "control.json"
IST = timezone(timedelta(hours=5, minutes=30))
GOALS = {   # what the brain tries to maximise (weights add up to 1). "balanced" = config.yaml weights
    "balanced": None,
    "viral": {"reach": 0.45, "spread": 0.35, "value": 0.10, "follow": 0.10, "sales": 0.0},
    "followers": {"reach": 0.20, "spread": 0.10, "value": 0.10, "follow": 0.60, "sales": 0.0},
    "sales": {"reach": 0.15, "spread": 0.10, "value": 0.15, "follow": 0.10, "sales": 0.50},
}
YT_GOALS = {   # YouTube brain: what to maximise. hook = % watched, reach = views, value = likes, follow = subscribers
    "balanced": None,
    "views": {"hook": 0.05, "reach": 0.60, "spread": 0.0, "value": 0.20, "follow": 0.15},
    "likes": {"hook": 0.10, "reach": 0.25, "spread": 0.0, "value": 0.55, "follow": 0.10},
    "subs": {"hook": 0.05, "reach": 0.20, "spread": 0.0, "value": 0.15, "follow": 0.60},
}
DEFAULT = {"yt_competitors": [], "yt_goal": "balanced", "goal": "balanced", "competitors": [], "formula_pages": [], "sales": False, "carousel": False, "sales_on_date": None, "paused": False, "last_update": 0, "started": None}


def now():
    return datetime.now(IST)


def load():
    try:
        s = json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        s = {}
    out = {**DEFAULT, **s}
    if not out["started"]:  # first ever run
        out["started"] = now().date().isoformat()
    return out


def save(s):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(s, indent=1), encoding="utf-8")


def tg_send(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text[:3900]}, timeout=30)
        except Exception as e:
            print("  telegram failed:", e)


def auto_turn_on(s):
    """sales_on_date reached -> sales ON automatically."""
    return False   # sales NEVER turn on by a date any more: only /sales on (and sales_allowed in config.yaml)
    d = s.get("sales_on_date")
    if d and not s["sales"] and now().date() >= datetime.fromisoformat(d).date():
        s["sales"], s["sales_on_date"] = True, None
        tg_send("💰 The sales-off period is over. Sales posts are now ON.\nTo stop them: /sales off")
        return True
    return False


def status_text(s):
    if s["sales"]:
        sales = "ON ✅ (B posts = value + bridge + START)"
    elif s.get("sales_on_date"):
        sales = f"OFF ⏸ (turns ON by itself on {s['sales_on_date']})"
    else:
        sales = "OFF ⏸ (turn on with /sales on)"
    g = s.get("goal", "balanced")
    note = " (sales are OFF, so this works like balanced for now)" if g == "sales" and not s["sales"] else ""
    return (f"⚙️ AUTOPILOT STATUS\nSales posts: {sales}\nInstagram goal: {g}{note}\n"
            f"Carousels: {'ON ✅' if s.get('carousel') else 'OFF ⏸ (turn on with /carousel on)'}\n"
            f"YouTube goal: {s.get('yt_goal', 'balanced')}\n"
            f"Posting: {'PAUSED 🛑' if s['paused'] else 'RUNNING ▶️'}\n\n"
            "Commands: /goal viral|followers|sales|balanced | /sales on|off|off 14 | /carousel on|off | /add page | /addformula page | /remove page | /pages | /ytadd | /ytgoal | /pause | /resume | /status")


def clean_name(x):
    x = x.strip().lower().rstrip("/")
    if "instagram.com/" in x:
        x = x.split("instagram.com/")[1].split("/")[0].split("?")[0]
    return x.lstrip("@").strip(" \"',")


def yt_pages_text(s):
    return "📋 YOUTUBE COMPETITORS: " + (", ".join(s["yt_competitors"]) or "none") + "\n(plus the ones in youtube/config.yaml)"


def pages_text(s):
    return ("📋 PAGES THE BRAIN STUDIES\nYour niche: " + (", ".join(s["competitors"]) or "none") +
            "\nOther niches (formulas): " + (", ".join(s["formula_pages"]) or "none") +
            "\n(plus the ones in insights/config.yaml)")


def handle(s, text):
    t = text.strip().lower().split()
    if not t:
        return None
    cmd = t[0].split("@")[0]          # "/sales@mybot" -> "/sales"
    arg = t[1:]
    if cmd in ("/start", "/help"):
        return "🤖 Remote control\n\n" + status_text(s)
    if cmd == "/status":
        return status_text(s)
    if cmd in ("/add", "/addformula"):
        key = "competitors" if cmd == "/add" else "formula_pages"
        names = [clean_name(a) for a in arg if clean_name(a)]
        if not names:
            return "Use: /add page_name   (or /addformula page_name). Several names are fine: /add a b c"
        for n in names:
            if n not in s[key]:
                s[key].append(n)
        return f"✅ Added {', '.join(names)} to {'your-niche pages' if key == 'competitors' else 'formula pages'}.\n" \
               "The brain studies them in the next competitor scan (every 3 days, or run Instagram Radar now).\n\n" + pages_text(s)
    if cmd == "/remove":
        names = [clean_name(a) for a in arg]
        for k in ("competitors", "formula_pages"):
            s[k] = [n for n in s[k] if n not in names]
        return "🗑 Removed.\n\n" + pages_text(s)
    if cmd in ("/ytadd", "/ytremove"):
        names = [clean_name(a.replace("youtube.com/", "instagram.com/")) for a in arg if clean_name(a)]
        if not names:
            return "Use: /ytadd channel_handle another_handle"
        if cmd == "/ytadd":
            for n in names:
                if n not in s["yt_competitors"]:
                    s["yt_competitors"].append(n)
            return "✅ Added to YouTube competitors. The YouTube brain studies them in its next scan (every 3 days).\n\n" + yt_pages_text(s)
        s["yt_competitors"] = [n for n in s["yt_competitors"] if n not in names]
        return "🗑 Removed.\n\n" + yt_pages_text(s)
    if cmd == "/ytpages":
        return yt_pages_text(s)
    if cmd == "/ytgoal":
        g = arg[0] if arg else ""
        if g not in YT_GOALS:
            return "Use: /ytgoal views | likes | subs | balanced\nNow: " + s.get("yt_goal", "balanced")
        s["yt_goal"] = g
        return f"🎯 YouTube goal: {g.upper()}. The YouTube brain now rewards that most."
    if cmd == "/pages":
        return pages_text(s)
    if cmd == "/goal":
        g = arg[0] if arg else ""
        if g not in GOALS:
            return "Use: /goal viral  |  /goal followers  |  /goal sales  |  /goal balanced\nNow: " + s.get("goal", "balanced")
        s["goal"] = g
        return {"viral": "🚀 Goal: VIRAL. The brain now rewards reach + shares most.",
                "followers": "➕ Goal: FOLLOWERS. The brain now rewards new followers most.",
                "sales": "💰 Goal: SALES. The brain rewards START comments most (works once sales are ON).",
                "balanced": "⚖️ Goal: BALANCED (reach, shares, saves, followers)."}[g]
    if cmd == "/pause":
        s["paused"] = True
        return "🛑 Paused. Nothing will be posted until you send /resume."
    if cmd == "/resume":
        s["paused"] = False
        return "▶️ Running again. Next post goes out on schedule."
    if cmd == "/carousel":
        if arg and arg[0] == "on":
            s["carousel"] = True
            return "🎠 Carousel posts ON. The next carousel slot will make and post one."
        if arg and arg[0] == "off":
            s["carousel"] = False
            return "⏸ Carousel posts OFF. Nothing will be made or posted until you send /carousel on."
        return "Use: /carousel on  or  /carousel off\nNow: " + ("ON" if s.get("carousel") else "OFF")
    if cmd == "/sales":
        if arg and arg[0] == "on":
            s["sales"], s["sales_on_date"] = True, None
            return "💰 Sales switch ON. NOTE: reels stay pure value until sales_allowed is true in config.yaml (the 100K+ lock)."
        if arg and arg[0] == "off":
            days = int(arg[1]) if len(arg) > 1 and arg[1].isdigit() else 0
            s["sales"] = False
            s["sales_on_date"] = (now().date() + timedelta(days=days)).isoformat() if days else None
            return (f"⏸ Sales posts OFF for {days} days (back ON on {s['sales_on_date']})." if days
                    else "⏸ Sales posts OFF until you send /sales on.") + "\nAll posts will be pure value."
        return "Use: /sales on  or  /sales off  or  /sales off 14"
    return "I don't know that command. Send /help"


def sync():
    """Read new Telegram messages, apply commands, reply. Returns current settings."""
    s = load()
    changed = auto_turn_on(s)
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    if tok and chat:
        try:
            r = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates",
                             params={"offset": s["last_update"] + 1, "timeout": 0}, timeout=30).json()
            for u in r.get("result", []):
                s["last_update"] = max(s["last_update"], u["update_id"])
                m = u.get("message") or {}
                if str(m.get("chat", {}).get("id")) != chat or not (m.get("text") or "").startswith("/"):
                    continue  # only you, only /commands
                reply = handle(s, m["text"])
                changed = True
                if reply:
                    tg_send(reply)
        except Exception as e:
            print("  could not read Telegram commands:", e)
    if changed or not FILE.exists():
        save(s)
    return s


def yt_goal_weights():
    return YT_GOALS.get(load().get("yt_goal", "balanced"))


def goal_weights():
    """Weights for the brain's score, or None = use config.yaml weights."""
    s = load()
    g = s.get("goal", "balanced")
    if g == "sales" and not s["sales"]:
        return None
    return GOALS.get(g)


def sales_on():
    return bool(sync()["sales"])


def paused():
    return bool(load()["paused"])


if __name__ == "__main__":
    s = sync()
    print("control:", s)

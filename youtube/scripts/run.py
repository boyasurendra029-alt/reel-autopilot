"""
python youtube/scripts/run.py make A      -> brain thinks, makes the morning Short (any niche)
python youtube/scripts/run.py make B      -> brain thinks, makes the evening Short (pure content, no sales)
python youtube/scripts/run.py publish     -> sends to YouTube through Buffer (or Telegram)
python youtube/scripts/run.py preview A   -> test design with sample text
"""
import shutil, sys
from pathlib import Path
from datetime import timedelta

from common import CFG, POSTS, load_brain, now, save_brain, telegram
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "insights" / "scripts"))
import brain as B
import maker
import publisher


def cleanup():
    cut = (now() - timedelta(days=30)).strftime("%Y%m%d")
    for d in (POSTS.iterdir() if POSTS.exists() else []):
        if d.is_dir() and d.name[:8] < cut:
            shutil.rmtree(d)


SAMPLE = {
    "topic": "sample", "title": "మీ **జీవితాన్ని** మార్చే 5 అలవాట్లు",
    "points": ["పొద్దున్నే లేచి ఫోన్ కాకుండా పది నిమిషాలు ఎండలో నడవండి.",
               "రోజుకి ఒక్క పేజీ అయినా పుస్తకం చదవడం అలవాటు చేసుకోండి.",
               "మీ జీతంలో కనీసం పది శాతం ముందే సేవ్ చేయండి.",
               "రాత్రి పడుకునే ముందు రేపటి మూడు పనులు రాసుకోండి.",
               "నెగటివ్ మాటలు మాట్లాడే వాళ్ళకి దూరంగా ఉండండి."],
    "yt_title": "Life maarche 5 alavatlu", "description": "Subscribe for daily Telugu value.", "tags": ["telugu"],
}


def main():
    cmd = sys.argv[1]
    brain = load_brain()
    try:
        if cmd in ("make", "publish"):
            try:
                import control
                control.sync()
                if control.paused():
                    print("⏸ Paused from Telegram (/pause). Nothing done.")
                    return
            except Exception as e:
                print("  control check skipped:", str(e)[:120])
        if cmd == "make":
            reel = sys.argv[2].upper()
            today = now().strftime("%Y-%m-%d")
            if sum(1 for p in brain["posts"] if p.get("made_on") == today) >= CFG.get("daily_cap", 2):
                print("📅 Daily limit reached (config: daily_cap). Skipping.")
                return
            B.think(brain)
            if reel == "A" and B.slow_mode(brain):
                print("🐢 Slow mode: skipping the morning Short today.")
                save_brain(brain)
                return
            plan = B.plan(brain, reel)
            print("📋 Plan:", {k: v for k, v in plan.items() if k not in ("playbook", "winners")})
            maker.make_short(brain, plan)
            cleanup()
        elif cmd == "publish":
            publisher.publish(brain)
        elif cmd == "preview":
            reel = sys.argv[2].upper()
            c = dict(SAMPLE)
            plan = {"reel": reel, "niche": "money_growth", "title_style": "test", "photos": sys.argv[3] if len(sys.argv) > 3 else "2",
                    "look": __import__("os").environ.get("LOOK", "classic"), "accent": "#1565C0", "n": 5}
            photos = None
            if len(sys.argv) > 4:
                from pathlib import Path
                pics = sorted(Path(sys.argv[4]).glob("*.jpg"))
                photos = pics[: int(plan["photos"])]
            maker.make_short(brain, plan, content=c, photos=photos)
            return
        save_brain(brain)
    except Exception as e:
        save_brain(brain)
        telegram(f"⚠️ YouTube autopilot problem ({cmd}): {e}\nOpen GitHub → Actions to see details.")
        raise


if __name__ == "__main__":
    main()

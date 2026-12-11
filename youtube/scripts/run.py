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
    "topic": "sample", "title": "పెట్రోల్ బంక్ కి వెళ్లే ప్రతివారూ ఇది **తప్పక** తెలుసుకోవాలి!",
    "points": ["ఉచిత తాగునీరు", "ఉచిత మరుగుదొడ్డి సదుపాయం", "ఎమర్జెన్సీ ఫోన్ సదుపాయం", "టైర్ గాలి ఉచితం",
               "ఫస్ట్ ఎయిడ్ బాక్స్ తప్పనిసరి", "ఇంధన నాణ్యత పరీక్షించే ఫిల్టర్ పేపర్", "ఫిర్యాదు కోసం నంబర్ బోర్డు"],
    "yt_title": "పెట్రోల్ బంక్ లో ఉచిత సేవలు ఇవే", "description": "పెట్రోల్ బంక్ కి వెళ్ళినప్పుడు ఈ ఉచిత సేవలు తప్పక తెలుసుకోండి. మీ ఫ్రెండ్స్ కి షేర్ చేయండి, సబ్స్క్రైబ్ చేయండి.", "tags": ["telugu"],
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
                    telegram("ℹ️ YouTube autopilot did nothing: it is PAUSED. Send /resume in Telegram.")
                    return
            except Exception as e:
                print("  control check skipped:", str(e)[:120])
        if cmd == "make":
            reel = sys.argv[2].upper()
            today = now().strftime("%Y-%m-%d")
            if sum(1 for p in brain["posts"] if p.get("made_on") == today) >= CFG.get("daily_cap", 2):
                print("📅 Daily limit reached (config: daily_cap). Skipping.")
                telegram(f"ℹ️ YouTube Short {reel} skipped: daily limit ({CFG.get('daily_cap', 2)}) already reached today.")
                return
            B.think(brain)
            if reel == "A" and B.slow_mode(brain):
                print("🐢 Slow mode: skipping the morning Short today.")
                telegram("ℹ️ YouTube Short A skipped today: slow mode is ON (views dropped).")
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
            plan = {"reel": reel, "niche": "daily_life", "format": "must_know", "title_style": "test", "photos": sys.argv[3] if len(sys.argv) > 3 else "2",
                    "look": __import__("os").environ.get("LOOK", "torn"), "accent": "#D11A1A", "n": 7}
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

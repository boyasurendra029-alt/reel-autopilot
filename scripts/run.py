"""
python scripts/run.py make A      -> brain thinks, then makes the growth reel   (pure content)
python scripts/run.py make B      -> brain thinks, then makes the sales reel    (content + bridge + CTA)
python scripts/run.py publish     -> posts the newest made reel to Instagram
python scripts/run.py preview A|B -> test design with sample text (no keys needed)
"""
import shutil, sys
from datetime import timedelta

from common import POSTS, ROOT, load_brain, now, save_brain, telegram
import brain as B
import maker
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parents[1] / "insights" / "scripts"))
import control  # noqa: E402
import publisher


def cleanup(brain):
    """Delete video files older than 30 days (Instagram already has them). Brain keeps all the data."""
    cut = (now() - timedelta(days=30)).strftime("%Y%m%d")
    for d in POSTS.iterdir():
        if d.is_dir() and d.name[:8] < cut:
            shutil.rmtree(d)


SAMPLE = {
    "topic": "Poor ga unchey 6 alavatlu",
    "title": "నిన్ను **పేదగా** ఉంచే 5 అలవాట్లు",
    "points": ["జీతం రాగానే ముందు ఖర్చులు, మిగిలితేనే సేవింగ్ అనుకుంటారు. అందుకే నెల చివర్లో ఎప్పుడూ ఖాళీ.",
               "రోజుకి 5 గంటలు రీల్స్ చూస్తారు, కానీ 1 గంట నేర్చుకోవడానికి టైమ్ లేదంటారు.",
               "అందరి ముందు గొప్పగా కనిపించాలని అప్పు చేసి మరీ ఫోన్లు, బట్టలు కొంటారు.",
               "'రేపటి నుంచి స్టార్ట్ చేస్తా' అని ప్రతిదీ వాయిదా వేసి సంవత్సరాలు గడిపేస్తారు.",
               "ఒకే జీతం మీద పూర్తిగా ఆధారపడతారు. అది ఆగితే లైఫ్ మొత్తం ఆగిపోతుంది."],
    "bridge": ["ఇవన్నీ తెలిసినా, సంపాదించే స్కిల్ లేకపోతే లైఫ్ మారదు.",
               "ఫోన్ తో రోజుకి 1 గంట నేర్చుకుంటే చాలు."],
    "cta": "ఫ్రీ రోడ్‌మ్యాప్ కావాలంటే 'START' అని కామెంట్ చేయండి",
    "caption": "ఇందులో నీకు ఎన్ని ఉన్నాయి? 👇\n#telugu #money",
}


def main():
    cmd = sys.argv[1]
    brain = load_brain()
    try:
        if cmd == "make":
            reel = sys.argv[2].upper()
            ctl = control.sync()
            if ctl["paused"]:
                print("🛑 Paused from Telegram: nothing made today.")
                return
            B.think(brain)
            if reel == "A" and B.slow_mode(brain):
                print("🐢 Slow mode: skipping the morning reel today.")
                save_brain(brain)
                return
            if reel == "B" and not ctl["sales"]:
                print("⏸ Sales are OFF (Telegram): making a pure-value post instead of the sales post.")
                reel = "A"
            plan = B.plan(brain, reel)
            print("📋 Plan:", plan)
            maker.make_reel(brain, plan)
            cleanup(brain)
        elif cmd == "publish":
            if control.sync()["paused"]:
                print("🛑 Paused from Telegram: not posting.")
                return
            publisher.publish(brain)
        elif cmd == "preview":
            reel = sys.argv[2].upper()
            c = dict(SAMPLE)
            if reel == "A":
                c.pop("bridge"); c.pop("cta")
            else:
                c["points"] = c["points"][:4]
            plan = {"reel": reel, "topic_category": "test", "title_style": "test",
                    "bridge_type": "test", "cta_type": "test",
                    "layout": __import__("os").environ.get("LAYOUT")}
            maker.make_reel(brain, plan, content=c)
            return  # preview never saves to the brain
        save_brain(brain)
    except Exception as e:
        save_brain(brain)
        telegram(f"⚠️ Autopilot problem ({cmd}): {e}\nOpen GitHub → Actions to see details.")
        raise


if __name__ == "__main__":
    main()

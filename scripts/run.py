"""
python scripts/run.py make A      -> brain thinks, then makes the growth reel   (pure content)
python scripts/run.py make B      -> brain thinks, then makes the sales reel    (content + bridge + CTA)
python scripts/run.py publish     -> posts the newest made reel to Instagram
python scripts/run.py preview A|B -> test design with sample text (no keys needed)
"""
import shutil, sys
from datetime import timedelta

from common import CFG, POSTS, ROOT, load_brain, now, save_brain, telegram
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
    "topic": "Teliyakunda manushulanu chadavadam ela",
    "title": "తెలియకుండా **మనుషులను** చదవడం ఎలా:",
    "points": ["కూర్చున్న వెంటనే **కాళ్ళు అడ్డంగా** పెట్టుకునే వారికి గొప్ప ఆశయాలు ఉంటాయి.",
               "మూడు సెకన్ల కంటే ఎక్కువ **కళ్ళలోకి** చూస్తే, అది ఖచ్చితంగా నకిలీ.",
               "మాట్లాడేటప్పుడు **చేతులు కదిలిస్తే** నిజం చెబుతున్నట్టు.",
               "**చేతులు కట్టుకుని** ఉండేవారు మనసులో మాట దాస్తున్నారు.",
               "మీ **బాడీ లాంగ్వేజ్** ని అనుకరిస్తే, వారికి మీరు నచ్చారు.",
               "చివరగా **స్వరం కిందకు** పోతే, ఆసక్తి ఉందని అర్థం."],
    "bridge": ["ఇవన్నీ తెలిసినా, సంపాదించే స్కిల్ లేకపోతే లైఫ్ మారదు.",
               "ఫోన్ తో రోజుకి 1 గంట నేర్చుకుంటే చాలు."],
    "cta": "ఫ్రీ రోడ్‌మ్యాప్ కావాలంటే 'START' అని కామెంట్ చేయండి",
    "pinned_comment": "నీకు ఇందులో ఏది జరిగింది? కామెంట్ చెయ్ 👇",
    "caption": "ఇందులో నీకు ఎన్ని తెలుసు? 👇 Save చేసుకో, ఫ్రెండ్ కి షేర్ చెయ్.\n#telugu #psychology #bodylanguage #darkpsychology #selfimprovement #nextversion",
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
            if reel == "B" and (not ctl["sales"] or not CFG.get("sales_allowed", False)):
                print("⏸ Sales are OFF (lock in config.yaml or Telegram): making a pure-value reel instead of the sales reel.")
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
                c["points"] = c["points"][:6]
            plan = {"reel": reel, "topic_category": "test", "title_style": "test",
                    "bridge_type": "test", "cta_type": "test",
                    "layout": __import__("os").environ.get("LAYOUT"), "n": len(c["points"])}
            maker.make_reel(brain, plan, content=c)
            return  # preview never saves to the brain
        save_brain(brain)
    except Exception as e:
        save_brain(brain)
        telegram(f"⚠️ Autopilot problem ({cmd}): {e}\nOpen GitHub → Actions to see details.")
        raise


if __name__ == "__main__":
    main()

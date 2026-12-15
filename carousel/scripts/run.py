"""
python scripts/run.py make A          -> brain thinks, makes the growth carousel (pure value)
python scripts/run.py make B          -> brain thinks, makes the sales carousel (value + bridge + CTA)
python scripts/run.py publish         -> posts it (Instagram) or sends it to Telegram
python scripts/run.py preview pairs A -> test design with sample text (needs only PEXELS_API_KEY for photos)
"""
import shutil, sys
from datetime import timedelta

from common import POSTS, load_brain, now, save_brain, telegram
import brain as B
import maker
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parents[2] / "insights" / "scripts"))
import control  # noqa: E402
import publisher


def cleanup():
    """Delete slide files older than 30 days (Instagram already has them). Brain keeps all data."""
    cut = (now() - timedelta(days=30)).strftime("%Y%m%d")
    for d in (POSTS.iterdir() if POSTS.exists() else []):
        if d.is_dir() and d.name[:8] < cut:
            shutil.rmtree(d)


SAMPLE = {
    "pairs": {
        "topic": "sample pairs", "title": "mood fix habits",
        "items": [
            {"problem": "morning lechaka,", "action": "sunlight loki vellu.",
             "why": ["Morning light **resets** your body clock", "**Brain alert** ga untadhi during the day",
                     "Night **sleep easy** ga vasthadhi", "**Mood better** avthadhi, calm ga untav", "Just **5-10 mins** chalu"],
             "photo_problem": "man waking up bed morning dark", "photo_action": "man silhouette sunrise",
             "photo_why": "sunrise window dark room"},
            {"problem": "stressed ga anipisthe,", "action": "gym ki vellu.",
             "why": ["Body lo unna **stress release** avthadhi", "Mood **instant** ga lift avthadhi",
                     "Mind **calm & sharp** ga untadhi", "**Confidence & discipline** build avthadhi",
                     "Night **sleep deep** ga vasthadhi"],
             "photo_problem": "stressed man hands on face dark", "photo_action": "man gym workout dark",
             "photo_why": "dark gym"},
            {"problem": "overthink chesthunte,", "action": "walk ki vellu.",
             "why": ["Overthinking **loop break** avthadhi", "Mental fog poyi **clarity** vasthadhi",
                     "Mind reset ayyi **relief** ga untadhi", "Kotha **ideas** natural ga flow avthayi",
                     "Problems ki **solutions** dorukuthayi"],
             "photo_problem": "man sitting alone sofa dark", "photo_action": "man walking road sunset",
             "photo_why": "evening street walk"},
            {"problem": "energy low ga unte,", "action": "protein thinu.",
             "why": ["Energy roju antha **steady** ga untadhi", "Afternoon **sugar crashes** rakunda untayi",
                     "Chala sepu **full** ga, satisfied ga untav", "Junk **cravings** automatic ga thaggipothayi",
                     "**Lean muscle & strength** build avthadhi"],
             "photo_problem": "tired man desk night", "photo_action": "healthy food bowl dark",
             "photo_why": "kitchen night"}],
        "bridge": ["Ee habits ni stable chesthayi, kani income maarchavu.",
                   "Phone tho roju 1 hour nerchukune okka skill life ni maarchesthundi."],
        "cta": "Free roadmap kavali ante 'START' ani comment cheyyi",
        "photo_end": "man looking city night window",
        "caption": "Ee 4 lo nuvvu ee roju edi start chesthav? 👇\nSave chesko, friend ki pampu.\n#telugu #selfimprovement #habits #motivation #discipline",
    },
    "list": {
        "topic": "sample list", "title": "4 M's ela **control** cheyali?", "cover_sub": "MIND • MOVEMENT • MONEY • MEALS",
        "photo_cover": "man laptop money dark",
        "items": [
            {"heading": "Ni **mind** ni control chey.", "bullets": ["Ni attention span and focus ni malli train chey.",
             "Nuvvu em consume chesthunnavo limit chey.", "Hard things first chesi ni mind ni build chey."],
             "tip": "Ni uncontrolled mind eh ni biggest enemy.", "photo": "man thinking dark"},
            {"heading": "Ni **movement** control chey.", "bullets": ["Daily ni body ni move chey (stretch, walk, exercise).",
             "Regular ga bayataki velli sunlight thisko.", "Workouts ni kuda meetings la schedule chesko."],
             "tip": "Ni choices ki ni body ne honest reflection.", "photo": "man running dark"},
            {"heading": "Ni **money** ni control chey.", "bullets": ["Money manage cheyadaniki oka budget system pettuko.",
             "Investments kante mundhu savings ki priority ivvu.", "Impulsive buying and purchases ni limit chey."],
             "tip": "Chala challenges ki money oka defense.", "photo": "wallet desk dark"},
            {"heading": "Ni **meals** ni control chey.", "bullets": ["Body ki nuvvu value ivvalane intention tho thinu.",
             "Junk kakunda, whole foods ki priority ivvu.", "Confusion rakunda mundhe meal prep chesko."],
             "tip": "Nuvvu em thinalo ni mood decide cheyakudadhu.", "photo": "healthy meal dark table"}],
        "closing": "Ee 4 M's ni nuvvu control cheyagaligithe.. ni life ni nuvve control cheyagalav.",
        "bridge": ["Ee 4 M's ni life ni set chesthayi.", "Kani 5th M — more income — kosam oka skill kavali."],
        "cta": "Aa skill roadmap kavali ante 'START' ani comment cheyyi",
        "photo_end": "man city lights night",
        "caption": "Ee 4 lo nuvvu dheni lo weak? 👇\nSave chesko.\n#telugu #selfimprovement #discipline #money #mindset",
    },
}


def main():
    cmd = sys.argv[1]
    brain = load_brain()
    try:
        if cmd == "make":
            reel = sys.argv[2].upper()
            ctl = control.sync()
            if not ctl.get("carousel"):
                print("⏸ Carousels are OFF (Telegram: /carousel on to turn them on). Nothing made.")
                return
            if ctl["paused"]:
                print("🛑 Paused from Telegram: nothing made today.")
                return
            B.think(brain)
            if reel == "A" and B.slow_mode(brain):
                print("🐢 Slow mode: skipping the growth post today (account safety).")
                save_brain(brain)
                return
            if reel == "B" and not ctl["sales"]:
                print("⏸ Sales are OFF (Telegram): making a pure-value post instead of the sales post.")
                reel = "A"
            plan = B.plan(brain, reel)
            print("📋 Plan:", {k: v for k, v in plan.items() if k not in ("playbook", "winners")})
            maker.make_carousel(brain, plan)
            cleanup()
        elif cmd == "publish":
            if not control.sync().get("carousel"):
                print("⏸ Carousels are OFF: nothing to post.")
                return
            if control.sync()["paused"]:
                print("🛑 Paused from Telegram: not posting.")
                return
            publisher.publish(brain)
        elif cmd == "preview":
            fmt, reel = sys.argv[2], sys.argv[3].upper()
            plan = {"reel": reel, "format": fmt, "topic_category": "test", "title_style": "test",
                    "bridge_type": "test", "cta_type": "test",
                    "layout": __import__("os").environ.get("LAYOUT")}
            ph = None
            if len(sys.argv) > 4:  # local test photos folder
                from pathlib import Path
                pics = sorted(Path(sys.argv[4]).glob("*.jpg"))
                n = 4 * 2 + 1 if fmt == "pairs" else 5 + 1
                ph = []
                for i in range(n):
                    if fmt == "pairs" and i < 8 and i % 2 == 0:
                        ph.append((pics[(2 * i) % len(pics)], pics[(2 * i + 1) % len(pics)]))
                    else:
                        ph.append(pics[(3 * i + 2) % len(pics)])
            maker.make_carousel(brain, plan, content=SAMPLE[fmt], photos=ph)
            return  # preview never saves to the brain
        save_brain(brain)
    except Exception as e:
        save_brain(brain)
        telegram(f"⚠️ Carousel autopilot problem ({cmd}): {e}\nOpen GitHub → Actions to see details.")
        raise


if __name__ == "__main__":
    main()

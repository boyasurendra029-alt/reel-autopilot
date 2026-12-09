"""THE PUBLISHER: sends the newest Short to YouTube through Buffer (free), or to Telegram if Buffer fails."""
import os, random, sys, time
from pathlib import Path

from common import CFG, REPO, now, telegram, yt_ready

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "insights" / "scripts"))
from buffer_api import buffer_ready, youtube_short  # noqa: E402


def testing_line(entry):
    w = entry.get("why", {})
    return "🧪 Brain testing → " + " | ".join(
        f"{k}: {v} ({w.get('why_' + k.split('_')[0], '')})".replace(" ()", "") for k, v in entry["labels"].items())


def hosts(entry):
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("PUBLISH_SHA") or os.environ.get("GITHUB_REF_NAME", "main")
    f = entry["folder"]
    return [f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{f}",
            f"https://raw.githubusercontent.com/{repo}/{sha}/{f}"]


def publish(brain):
    todo = [p for p in brain["posts"] if not p["published"] and not p.get("failed")]
    if not todo:
        print("Nothing to publish.")
        return None
    entry = todo[-1]
    if CFG["youtube"].get("post_mode", "buffer") == "telegram" or not buffer_ready():
        return send_to_telegram(entry)
    time.sleep(random.randint(0, 3 * 60))
    last = None
    for base in hosts(entry):
        try:
            pid = youtube_short(entry["yt_title"].replace("**", "")[:90] + " #Shorts",
                                entry["description"] + "\n\n#Shorts", f"{base}/short.mp4")
        except Exception as e:
            last = e
            print("  Buffer try failed, trying backup host:", str(e)[:200])
            continue
        if not pid:
            telegram("⚠️ No YouTube channel is connected in Buffer (Buffer → Channels → add YouTube). Sending this Short here.")
            return send_to_telegram(entry)
        entry.update(published=True, buffer_id=pid, published_at=now().isoformat())
        telegram(f"✅ YouTube Short {entry['reel']} sent to Buffer → posting now\n{entry['yt_title']}\n{testing_line(entry)}",
                 photo=REPO / entry["folder"] / "cover.png")
        print(f"🚀 Sent Short {entry['reel']} to Buffer: {pid}")
        return entry
    telegram(f"⚠️ Buffer could not post this Short ({str(last)[:200]}). Sending it here so you can post by hand.")
    return send_to_telegram(entry)


def send_to_telegram(entry):
    f = REPO / entry["folder"]
    ok = telegram(f"▶️ YouTube Short ready ({entry['labels']['niche']})\n\n"
                  "1. Tap video → ⋮ → Save\n2. YouTube app → + → Short → choose video\n"
                  "3. Paste the TITLE (next message) → Next\n"
                  "4. Paste the DESCRIPTION (message after) → Upload\n\n" + testing_line(entry), video=f / "short.mp4")
    ok = telegram(entry["yt_title"]) and ok
    ok = telegram(entry["description"]) and ok
    if not ok:
        raise RuntimeError("Could not send to Telegram. Check TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets.")
    entry.update(published=True, manual=True, published_at=now().isoformat())
    print(f"📲 Sent Short {entry['reel']} to Telegram")
    return entry

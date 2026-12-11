"""THE PUBLISHER: sends the newest Short to YouTube through Buffer (free), or to Telegram if Buffer fails."""
import os, random, sys, time
from pathlib import Path

from common import CFG, REPO, now, telegram, yt_ready

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "insights" / "scripts"))
from buffer_api import buffer_ready, post_info, youtube_short  # noqa: E402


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


def wait_result(pid, minutes=4):
    """Ask Buffer what happened to the post: ('sent'|'failed'|'pending', error text, link)."""
    last = None
    for _ in range(minutes * 4):
        try:
            info = post_info(pid) or {}
        except Exception as e:
            print("  could not read Buffer status:", str(e)[:120])
            time.sleep(15)
            continue
        st = str(info.get("status", "")).lower()
        err = (info.get("error") or {}).get("message") if isinstance(info.get("error"), dict) else info.get("error")
        last = (st, err, info.get("externalLink"))
        if err or st in ("error", "failed"):
            return "failed", err or st, None
        if st == "sent" or info.get("externalLink") or info.get("sentAt"):
            return "sent", None, info.get("externalLink")
        time.sleep(15)
    return "pending", None, None


def publish(brain):
    todo = [p for p in brain["posts"] if not p["published"] and not p.get("failed")]
    if not todo:
        print("Nothing to publish.")
        telegram("ℹ️ YouTube: nothing was made to publish (the make step skipped or failed). Open GitHub → Actions → open the run → 'Brain thinks + makes the Short'.")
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
        state, err, link = wait_result(pid)
        print(f"🚀 Sent Short {entry['reel']} to Buffer: {pid} -> {state} {err or ''}")
        if state == "failed":
            entry["buffer_error"] = err
            telegram(f"⚠️ Buffer accepted the Short but YouTube posting FAILED.\nBuffer says: {err}\n"
                     "Sending the video here so you can upload it by hand.")
            entry.update(published=False, manual=True)
            return send_to_telegram(entry)
        note = {"sent": "✅ LIVE on YouTube" + (f"\n{link}" if link else ""),
                "pending": "⏳ Buffer is still posting it (check Buffer → Publish in a few minutes)"}[state]
        telegram(f"{note}\nShort {entry['reel']}: {entry['yt_title']}\n{testing_line(entry)}", photo=REPO / entry["folder"] / "cover.png")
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

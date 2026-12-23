"""THE PUBLISHER: posts the newest made reel to Instagram with the official API."""
import os, random, time

from common import CFG, ROOT, ig, ig_user, instagram_ready, now, telegram
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "insights" / "scripts"))
from buffer_api import buffer_ready, create_post  # noqa: E402


def wait_ready(cid, minutes=10):
    for _ in range(minutes * 6):
        st = ig("GET", cid, fields="status_code,status").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video ({st})")
        time.sleep(10)
    raise RuntimeError("Instagram took too long to process the video")


def hosts(entry):
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("PUBLISH_SHA") or os.environ.get("GITHUB_REF_NAME", "main")
    f = entry["folder"]
    return [f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{f}",          # correct video type, fast CDN
            f"https://raw.githubusercontent.com/{repo}/{sha}/{f}"]    # backup


def publish(brain):
    todo = [p for p in brain["posts"] if not p["published"] and not p.get("failed")]
    if not todo:
        print("Nothing to publish.")
        return None
    entry = todo[-1]

    if not instagram_ready():
        if buffer_ready():
            return send_to_buffer(entry)
        return send_to_telegram(entry)

    time.sleep(random.randint(0, 8 * 60))  # small random wait so timing looks natural

    uid, username = ig_user()
    lim = ig("GET", f"{uid}/content_publishing_limit", fields="quota_usage")
    if (lim.get("data") or [{}])[0].get("quota_usage", 0) >= 10:
        raise RuntimeError("Safety stop: 10+ API posts in the last 24 hours")

    last = None
    for base in hosts(entry):
        try:
            c = ig("POST", f"{uid}/media", media_type="REELS", video_url=f"{base}/reel.mp4",
                   cover_url=f"{base}/reel.jpg", caption=entry["caption"], share_to_feed="true")
            wait_ready(c["id"])
            res = ig("POST", f"{uid}/media_publish", creation_id=c["id"])
            entry.update(published=True, media_id=res["id"], published_at=now().isoformat())
            print(f"🚀 PUBLISHED reel {entry['reel']} on @{username}: {res['id']}")
            telegram(f"✅ Posted Reel {entry['reel']} ({'sales' if entry['reel'] == 'B' else 'growth'})\n"
                     f"Topic: {entry['topic']}\nTesting: {entry['labels']}",
                     photo=ROOT / entry["folder"] / "reel.jpg")
            return entry
        except Exception as e:
            last = e
            print("  publish try failed, trying backup host:", e)
    entry["failed"] = str(last)[:300]
    raise RuntimeError(f"Publishing failed: {last}")


def pin_note(entry):
    """Instagram does not let any tool pin a comment, so the comment is sent to you: paste, pin, reply fast."""
    pc = (entry.get("pinned_comment") or "").strip()
    if pc:
        telegram("📌 PIN THIS COMMENT (first 10 minutes matter)\n1. Open the reel on Instagram -> comment this -> hold it -> Pin\n"
                 "2. Reply to every comment in the first hour.\n\n" + pc)


def send_to_telegram(entry):
    """TELEGRAM MODE: no Instagram token yet -> send the ready reel to you. You post it in 30 seconds."""
    kind = "Reel A (growth)" if entry["reel"] == "A" else "Reel B (sales, START)"
    ok = telegram(f"🎬 Today's {kind} is ready!\n\n1. Tap video → ⋮ → Save to gallery\n"
                  f"2. Instagram → + → Reel → choose video\n3. Add trending music (optional)\n"
                  f"4. Paste the caption from the next message → Share",
                  video=ROOT / entry["folder"] / "reel.mp4")
    ok = telegram(entry["caption"]) and ok  # separate message = easy to copy
    pin_note(entry)
    if not ok:
        raise RuntimeError("Could not send the reel to Telegram. Check TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets.")
    entry.update(published=True, manual=True, published_at=now().isoformat())
    print(f"📲 Sent reel {entry['reel']} to Telegram (Telegram mode — add IG_ACCESS_TOKEN for full auto)")
    return entry


def send_to_buffer(entry):
    """BUFFER MODE: Buffer (Meta-approved app) posts it on Instagram for you. If Buffer fails -> Telegram."""
    base = hosts(entry)[0]
    try:
        pid = create_post(entry["caption"], [{"video": {"url": f"{base}/reel.mp4", "metadata": {"thumbnailOffset": 4500}}}], "reel")
    except Exception as e:
        print("  Buffer failed:", e)
        telegram(f"⚠️ Buffer could not post this one ({str(e)[:200]}).\nSending it here so you can post by hand.")
        return send_to_telegram(entry)
    entry.update(published=True, buffer_id=pid, published_at=now().isoformat())
    telegram(f"✅ Reel {entry['reel']} sent to Buffer → posting on Instagram now\n"
             f"Topic: {entry['topic']}\nTesting: {entry['labels']}", photo=ROOT / entry["folder"] / "reel.jpg")
    pin_note(entry)
    print(f"🚀 Sent reel {entry['reel']} to Buffer: {pid}")
    return entry

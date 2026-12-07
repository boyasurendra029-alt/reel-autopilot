"""THE PUBLISHER: posts the newest carousel (official Instagram API) or sends it to Telegram (Telegram mode)."""
import os, random, time

from common import CFG, REPO, ig, ig_user, instagram_ready, now, telegram, telegram_album
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "insights" / "scripts"))
from buffer_api import buffer_ready, create_post  # noqa: E402


def wait_ready(cid, minutes=6):
    for _ in range(minutes * 6):
        st = ig("GET", cid, fields="status_code").get("status_code")
        if st in (None, "FINISHED"):
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the post ({st})")
        time.sleep(10)
    raise RuntimeError("Instagram took too long")


def hosts(entry):
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("PUBLISH_SHA") or "main"
    f = entry["folder"]
    return [f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{f}", f"https://raw.githubusercontent.com/{repo}/{sha}/{f}"]


def testing_line(entry):
    w = entry.get("why", {})
    parts = [f"{k}: {v} ({w.get('why_' + k.split('_')[0], '')})".replace(" ()", "")
             for k, v in entry["labels"].items()]
    return "🧪 Brain testing → " + " | ".join(parts)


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

    time.sleep(random.randint(0, 8 * 60))  # natural timing
    uid, username = ig_user()
    lim = ig("GET", f"{uid}/content_publishing_limit", fields="quota_usage")
    if (lim.get("data") or [{}])[0].get("quota_usage", 0) >= 10:
        raise RuntimeError("Safety stop: 10+ API posts in the last 24 hours")

    last = None
    for base in hosts(entry):
        try:
            kids = []
            for s in entry["slides"]:
                k = ig("POST", f"{uid}/media", image_url=f"{base}/{s}", is_carousel_item="true")
                kids.append(k["id"])
            for k in kids:
                wait_ready(k)
            c = ig("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption=entry["caption"])
            wait_ready(c["id"])
            res = ig("POST", f"{uid}/media_publish", creation_id=c["id"])
            entry.update(published=True, media_id=res["id"], published_at=now().isoformat())
            print(f"🚀 PUBLISHED carousel {entry['reel']} on @{username}: {res['id']}")
            telegram(f"✅ Posted carousel {entry['reel']} ({'sales' if entry['reel'] == 'B' else 'growth'})\n"
                     f"Topic: {entry['topic']}\n{testing_line(entry)}",
                     photo=REPO / entry["folder"] / entry["slides"][0])
            return entry
        except Exception as e:
            last = e
            print("  publish try failed, trying backup host:", e)
    entry["failed"] = str(last)[:300]
    raise RuntimeError(f"Publishing failed: {last}")


def send_to_telegram(entry):
    kind = "Growth carousel" if entry["reel"] == "A" else f"Sales carousel ({CFG['cta_keyword']})"
    files = [REPO / entry["folder"] / s for s in entry["slides"]]
    ok = telegram_album(files, f"🎠 {kind} ready — {len(files)} slides")
    ok = telegram("📲 How to post (1 min):\n1. Open the album → save all photos\n"
                  "2. Instagram → + → Post → select all slides IN ORDER (1, 2, 3...)\n"
                  "3. Add music (optional, slowed/calm songs suit this style)\n"
                  "4. Paste the caption from the next message → Share\n\n" + testing_line(entry)) and ok
    ok = telegram(entry["caption"]) and ok
    if not ok:
        raise RuntimeError("Could not send to Telegram. Check TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets.")
    entry.update(published=True, manual=True, published_at=now().isoformat())
    print(f"📲 Sent carousel {entry['reel']} to Telegram (add IG_ACCESS_TOKEN for full auto)")
    return entry


def send_to_buffer(entry):
    """BUFFER MODE: Buffer (Meta-approved app) posts it on Instagram for you. If Buffer fails -> Telegram."""
    base = hosts(entry)[0]
    try:
        pid = create_post(entry["caption"], [{"image": {"url": f"{base}/{s}"}} for s in entry["slides"]], "post")
    except Exception as e:
        print("  Buffer failed:", e)
        telegram(f"⚠️ Buffer could not post this one ({str(e)[:200]}).\nSending it here so you can post by hand.")
        return send_to_telegram(entry)
    entry.update(published=True, buffer_id=pid, published_at=now().isoformat())
    telegram(f"✅ Carousel {entry['reel']} sent to Buffer → posting on Instagram now\n"
             f"Topic: {entry['topic']}\n{testing_line(entry)}", photo=REPO / entry["folder"] / entry["slides"][0])
    print(f"🚀 Sent carousel {entry['reel']} to Buffer: {pid}")
    return entry

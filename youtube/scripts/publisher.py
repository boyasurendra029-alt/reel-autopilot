"""THE PUBLISHER: uploads the newest Short to YouTube (after Google audit) or sends it to Telegram (Telegram mode)."""
import json, random, time

from common import CFG, REPO, auto_upload, now, telegram, yt, yt_ready


def testing_line(entry):
    w = entry.get("why", {})
    return "🧪 Brain testing → " + " | ".join(
        f"{k}: {v} ({w.get('why_' + k.split('_')[0], '')})".replace(" ()", "") for k, v in entry["labels"].items())


def publish(brain):
    todo = [p for p in brain["posts"] if not p["published"] and not p.get("failed")]
    if not todo:
        print("Nothing to publish.")
        return None
    entry = todo[-1]
    if not auto_upload():
        return send_to_telegram(entry)

    time.sleep(random.randint(0, 5 * 60))
    video = REPO / entry["folder"] / "short.mp4"
    meta = {"snippet": {"title": entry["yt_title"][:100], "description": entry["description"][:4900],
                        "tags": entry["tags"][:15], "categoryId": CFG["youtube"]["category_id"],
                        "defaultLanguage": "te", "defaultAudioLanguage": "te"},
            "status": {"privacyStatus": CFG["youtube"]["privacy"], "selfDeclaredMadeForKids": False}}
    try:
        start = yt("POST", "https://www.googleapis.com/upload/youtube/v3/videos",
                   params={"uploadType": "resumable", "part": "snippet,status"},
                   headers={"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4"},
                   data=json.dumps(meta))
        res = yt("PUT", start.headers["Location"], headers={"Content-Type": "video/mp4"}, data=video.read_bytes()).json()
    except Exception as e:
        entry["failed"] = str(e)[:300]
        raise
    entry.update(published=True, video_id=res["id"], published_at=now().isoformat())
    print(f"🚀 UPLOADED Short {entry['reel']}: https://youtube.com/shorts/{res['id']}")
    telegram(f"✅ YouTube Short posted\n{entry['yt_title']}\nhttps://youtube.com/shorts/{res['id']}\n{testing_line(entry)}")
    return entry


def send_to_telegram(entry):
    f = REPO / entry["folder"]
    ok = telegram(f"▶️ YouTube Short ready ({entry['labels']['niche']})\n\n"
                  "1. Tap video → ⋮ → Save\n2. YouTube app → + → Short → choose video\n"
                  "3. Add a sound (optional)\n4. Paste the TITLE (next message) → Next\n"
                  "5. Paste the DESCRIPTION (message after) → Upload\n\n" + testing_line(entry), video=f / "short.mp4")
    ok = telegram(entry["yt_title"]) and ok
    ok = telegram(entry["description"]) and ok
    if not ok:
        raise RuntimeError("Could not send to Telegram. Check TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets.")
    entry.update(published=True, manual=True, published_at=now().isoformat())
    note = "" if yt_ready() else " (connect your YouTube channel so the brain can learn)"
    print(f"📲 Sent Short {entry['reel']} to Telegram{note}")
    return entry

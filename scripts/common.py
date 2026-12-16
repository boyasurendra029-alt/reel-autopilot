"""Shared helpers: settings, brain file, Gemini (free), Instagram API, Telegram."""
import json, math, os, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
BRAIN_FILE = ROOT / "brain" / "brain.json"
EMB_FILE = ROOT / "brain" / "topic_vectors.json"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
IST = timezone(timedelta(hours=5, minutes=30))


def now():
    return datetime.now(IST)


# ------------------------------------------------------------ brain file
def load_brain():
    if BRAIN_FILE.exists():
        return json.loads(BRAIN_FILE.read_text(encoding="utf-8"))
    return {"posts": [], "playbook": [], "baseline": {}, "last_report": ""}


def save_brain(b):
    BRAIN_FILE.parent.mkdir(exist_ok=True)
    BRAIN_FILE.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------ Gemini (free tier)
_MODELS = None


def text_models():
    """Your chosen models first, then any other free 'flash' model Google currently offers."""
    global _MODELS
    if _MODELS is not None:
        return _MODELS
    models = list(CFG["ai"]["text_models"])
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params={"key": os.environ["GEMINI_API_KEY"], "pageSize": 200}, timeout=60)
        for m in r.json().get("models", []):
            name = m["name"].replace("models/", "")
            bad = ("image", "tts", "audio", "live", "embedding", "vision", "exp", "preview")
            if ("flash" in name and "generateContent" in m.get("supportedGenerationMethods", [])
                    and not any(x in name for x in bad) and name not in models):
                models.append(name)
    except Exception as e:
        print("  could not list Gemini models:", e)
    _MODELS = models
    return models


def gemini(prompt, want_json=True, temperature=0.9):
    """Patient Gemini call: tries every model, waits and retries for ~10 min when Google is busy."""
    key = os.environ["GEMINI_API_KEY"]
    cfg = {"temperature": temperature}
    if want_json:
        cfg["responseMimeType"] = "application/json"
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg}
    models, last = text_models(), None
    for rnd, wait in enumerate([20, 60, 120, 240, 0]):
        for model in list(models):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": key}, json=body, timeout=180)
            except Exception as e:
                last = f"{model}: {e}"
                continue
            if r.status_code == 200:
                try:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(txt) if want_json else txt
                except Exception as e:  # blocked / malformed answer -> try next
                    last = f"{model}: bad answer {e}"
                    continue
            last = f"{model}: {r.status_code} {r.text[:200]}"
            if r.status_code in (400, 404):
                models.remove(model)  # model not available any more
            print("  gemini busy/failed ->", last[:160])
        if not models:
            break
        if wait:
            print(f"  Google AI busy, waiting {wait}s then trying again (round {rnd + 2}/5)...")
            time.sleep(wait)
    raise RuntimeError("Gemini failed after ~10 min of retries: " + str(last))


def embed(texts):
    """Meaning-vectors for topics (used to block repeated ideas). Returns list or None."""
    try:
        model = CFG["ai"]["embed_model"]
        reqs = [{"model": f"models/{model}", "content": {"parts": [{"text": t}]},
                 "outputDimensionality": 256} for t in texts]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
            params={"key": os.environ["GEMINI_API_KEY"]}, json={"requests": reqs}, timeout=120)
        r.raise_for_status()
        return [e["values"] for e in r.json()["embeddings"]]
    except Exception as e:
        print("  embedding unavailable, using word check instead:", e)
        return None


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb + 1e-9)


# ------------------------------------------------------------ Instagram official API
GRAPH = "https://graph.instagram.com"


def ig(method, path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    for attempt in range(3):
        r = requests.request(method, f"{GRAPH}/{path}", params=params, timeout=120)
        if r.ok:
            return r.json()
        if r.status_code >= 500:
            time.sleep(10)
            continue
        raise RuntimeError(f"Instagram API {path}: {r.status_code} {r.text[:400]}")
    raise RuntimeError(f"Instagram API {path}: server error")


def ig_user():
    me = ig("GET", "me", fields="user_id,username")
    return me.get("user_id") or me["id"], me.get("username", "")


# ------------------------------------------------------------ Telegram (optional, free)
def telegram(text, photo=None, video=None):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return False
    try:
        if video:
            with open(video, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{tok}/sendVideo",
                                  data={"chat_id": chat, "caption": text[:1000], "supports_streaming": "true"},
                                  files={"video": f}, timeout=180)
        elif photo:
            with open(photo, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{tok}/sendPhoto",
                                  data={"chat_id": chat, "caption": text[:1000]}, files={"photo": f}, timeout=60)
        else:
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              data={"chat_id": chat, "text": text[:4000]}, timeout=60)
        r.raise_for_status()
        return True
    except Exception as e:
        print("  telegram failed:", e)
        return False


def instagram_ready():
    """Full auto only when the Instagram token secret is added. Otherwise Telegram mode."""
    return bool(os.environ.get("IG_ACCESS_TOKEN", "").strip())


def png_size(path):
    """(width, height) of a PNG without extra libraries."""
    import struct
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def char_catalog():
    """All character pictures, grouped by style. Style is detected from the picture SHAPE, not the folder:
    tall picture (full body) -> "full", wide / square picture (face, head+shoulders) -> "closeup".
    Returns {"full": {name: Path}, "closeup": {name: Path}}."""
    out = {"full": {}, "closeup": {}}
    for f in sorted((ROOT / "assets" / "character").rglob("*.png")):
        try:
            w, h = png_size(f)
        except Exception:
            continue
        out["closeup" if w / max(h, 1) > 0.75 else "full"][f.stem] = f
    if not out["closeup"] and out["full"] and CFG.get("auto_closeup", True):
        out["closeup"] = _auto_closeups(out["full"])     # no close-up pictures uploaded: crop head+shoulders from the full-body ones
    return {k: v for k, v in out.items() if v}


_AUTO = {}


def _auto_closeups(full):
    """Head + shoulders close-ups cut automatically from the existing full-body pictures (top 42%)."""
    import subprocess, tempfile
    if _AUTO.get("done") is not None:
        return _AUTO["done"]
    d = Path(tempfile.mkdtemp(prefix="closeup_"))
    res = {}
    for name, f in full.items():
        try:
            w, h = png_size(f)
            out = d / f"{name}.png"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-vf", f"crop={w}:{int(h * 0.42)}:0:0", str(out)],
                           check=True, capture_output=True)
            res[name] = out
        except Exception:
            continue
    _AUTO["done"] = res
    return res


AUDIO_EXT = (".mp3", ".mpeg", ".mpga", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac", ".mp4", ".wma")   # WhatsApp audio is often .mpeg


def is_audio(p):
    return p.is_file() and p.suffix.lower() in AUDIO_EXT


def music_tracks(mood=None):
    """Track files for a mood folder (assets/music/<mood>/), or the loose files in assets/music."""
    base = ROOT / "assets" / "music"
    folder = base / mood if mood and (base / mood).is_dir() else base
    tr = sorted(x for x in folder.glob("*") if is_audio(x))
    if not tr and folder != base:
        tr = sorted(x for x in base.glob("*") if is_audio(x))
    return tr

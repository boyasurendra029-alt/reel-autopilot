# CAROUSEL AUTOPILOT — 100% Free Real-Photo Carousels (separate from reels)

Style: dark cinematic real photos + white Tenglish text (like "morning lechaka, / sunlight loki vellu.").

```
Roju 9:00 AM -> Carousel A (pure value -> saves, shares, followers)
Roju 9:00 PM -> Carousel B (value + last slide bridge + "Comment START" -> sales)

2 formats (brain tests which works better):
 pairs : "problem," / "action." slide  +  "WHY?" slide (5 reasons)  x4  + last slide   = 9 slides
 list  : cover title + (001)(002)... slides with 3 bullets + tip bubble + last slide = 6 slides

Prathi run lo:
 1. SEE     : old posts stats (reach, shares, saves, follows, START comments)
 2. THINK   : smart testing - winners ekkuva, 10% always new tests, recent results ekkuva count
 3. CREATE  : new topic (never repeat) -> 3 drafts -> AI judge best one -> safety check
 4. PHOTOS  : Pixabay free real photos (same photo never twice)
 5. DESIGN  : slides 1080x1350 -> Instagram / Telegram
 6. PROTECT : scam-words block, reach drop alarm -> slow mode
 Sunday weekly report, 1st of month monthly report (Telegram)
```
Cost: ₹0 — GitHub + Gemini + Pixabay + Telegram (+ Instagram API later).

## TELEGRAM MODE
`IG_ACCESS_TOKEN` secret lekapothe slides album ga Telegram ki vastayi. Save → Instagram → Post → slides order lo select → music add → caption paste → Share.
Token add chesthe automatic ga full auto.

## SETUP
1. Ee `carousel` folder mee reel-autopilot repo lo untundi.
2. **Add file → Upload files** → `config.yaml`, `README.md`, `scripts`, `assets` → Commit.
3. **Add file → Create new file** → `.github/workflows/autopilot.yml` → paste → Commit. Same for `.github/workflows/refresh-token.yml`.
4. Pixabay key: https://pixabay.com/api/docs/ → free account → page lo "key" copy.
5. Settings → Secrets and variables → Actions → New repository secret:
   `GEMINI_API_KEY`, `PIXABAY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (reels lo vadina same values).
   Later: `IG_ACCESS_TOKEN`, `GH_PAT`.
6. Actions → enable → **Carousel Autopilot → Run workflow → B** → Telegram lo album vastundi.

## Marchali anukunte (`config.yaml`)
| Emi | Ekkada |
|---|---|
| Keyword | `cta_keyword` |
| Top small text | `page: watermark` |
| Last slide text | `end_title`, `end_sub` |
| Habits count / points | `pairs_items`, `list_items`, `why_points` |
| Photo darkness | `theme: photo_darkness` (0.4 dark – 0.8 bright) |
| START colour | `theme: keyword` |
| Topics | `topic_categories` |
| Time | `.github/workflows/autopilot.yml` cron (UTC = IST − 5:30) |

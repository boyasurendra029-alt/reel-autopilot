# YOUTUBE SHORTS AUTOPILOT — 100% Free, Self-Learning Telugu Shorts

```
Roju 12:00 PM -> Short A (brain chooses niche: money_growth / facts / news / psychology)
Roju  6:00 PM -> Short B (pure content, brain chooses niche)

Design (9:16 white): top 30% = 1 or 2 real photos | title (1-2 red words) + red line | points one by one | 6 sec

Prathi run lo:
 1. SEE     : YouTube stats - views, % watched, likes, shares, subscribers (hand-uploaded Shorts kuda, title match)
    MARKET  : every 3 days top viral Telugu Shorts of the week (other channels) chusi angles nerchukuntundi
    DEMAND  : YouTube search box lo Telugu people em search chesthunnaro (free) -> topics + tags
    VIEWERS : mee comments lo "next video on..." requests -> next topics
 2. THINK   : smart testing - niche, title style, title length, 1 or 2 photos; winners ekkuva, 10% new tests
 3. LEARN   : best vs worst Shorts compare -> rules
 4. CREATE  : new topic (reels/carousels topics kuda repeat kaadu) -> 3 drafts -> judge -> 5 titles, best wins
 5. TRUTH   : facts + news -> Gemini + Google Search fact check (wrong point = fix or reject)
 6. PHOTOS  : free real photos, Gemini looks + picks best match
 7. VIDEO   : 6 sec, points pop in one by one -> Telegram (or YouTube after audit)
 Sunday weekly + 1st monthly report (Telegram)
```

## Modes
- **Telegram mode** (start): Short + title + description Telegram ki vastayi -> YouTube app lo upload.
- **Brain learning**: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` secrets add chesthe -> stats chadivi learn chestundi.
- **Full auto**: Google audit pass ayyaka `config.yaml` lo `auto_upload: true`.
  (Audit lekunda API upload chesina videos private lock avuthayi - anduke default false.)

## Marchali anukunte (`youtube/config.yaml`)
| Emi | Ekkada |
|---|---|
| Niches | `niches` |
| Points count | `points: A / B` |
| Video length | `video_seconds` |
| Colours | `theme` |
| Time | `.github/workflows/youtube.yml` cron (UTC = IST − 5:30) |
| Music | `youtube/assets/music/` lo royalty-free .mp3 (lekapothe silent) |

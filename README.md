# REEL AUTOPILOT — 100% Free, Self-Learning Instagram Reels

Okkasari setup chesthe chalu. Roju 2 reels automatic ga create + post avuthayi. Brain prathi roju results chusi improve avuthundi.

```
Roju 1:00 PM  -> Reel A  (pure viral content -> reach + followers)
Roju 7:30 PM  -> Reel B  (pure content + 2 bridge lines + CTA "START" -> sales)

Prathi run lo:
 1. COLLECT  : paata reels stats (reach, shares, saves, START comments) chaduvutundi
 2. SCORE    : Viral score (title+points)  |  Comment rate = START comments / 1000 reach (bridge+CTA)
 3. LEARN    : top vs worst reels compare chesi "rules" raasukuntundi (brain/brain.json)
 4. PLAN     : 80% winning formula + 20% kotha experiments (topic, title, bridge, CTA)
 5. CREATE   : kotha topic (eppudu repeat kaadu) -> Telugu text -> quality check -> image -> 5 sec video
 6. POST     : Instagram official API -> Superprofile auto DM -> sale
 Sunday      : Telegram lo weekly report
```

Cost: ₹0 — GitHub (server) + Gemini (AI) + Instagram official API + Telegram. Laptop/phone off unna pani chestundi.

---

## SETUP (okkasari, laptop lo ~45 min)

### STEP 1 — Instagram Professional account
Instagram → Settings → Account type and tools → **Switch to professional account** (Creator / Business).

### STEP 2 — GitHub repo
1. github.com lo free account.
2. **New repository** → name `reel-autopilot` → **Public** → Create.
   *(Public enduku: Instagram video ni ikkadi nunchi download chesukuntundi. Mee keys anni **Secrets** lo safe ga untayi, evvariki kanipinchavu.)*
3. **Add file → Upload files** → zip lo unna `config.yaml`, `README.md`, `scripts`, `assets`, `posts` drag & drop → **Commit**.
4. `.github` folder computer lo hidden ga undochu. Anduke:
   **Add file → Create new file** → name: `.github/workflows/autopilot.yml` → zip lo aa file content copy-paste → Commit.
   Same ga `.github/workflows/refresh-token.yml` kooda.

### STEP 3 — Gemini API key (free)
https://aistudio.google.com/apikey → **Create API key** → copy.

### STEP 4 — Instagram token (official, free)
1. https://developers.facebook.com → **My Apps → Create App**.
2. Use case: **"Manage messaging & content on Instagram"** → create.
3. **App roles → Roles → Add People → Instagram Tester** → mee Instagram username.
   Instagram app lo: Settings → **Website permissions → Apps and websites → Tester invites → Accept**.
4. Left menu **Instagram → API setup with Instagram login → Generate access tokens → Add account** → login → allow → **Generate token** → copy.
   (Permissions: `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_comments` — comments chadavadaniki brain ki kavali.)
   App "Development" mode lo unna parledu — mee sontha account kabatti App Review avasaram ledu.

### STEP 5 — GitHub token (Instagram token auto-renew kosam)
Instagram token 60 days lo expire. Bot prathi Monday renew chestundi. Daaniki:
GitHub → Settings → Developer settings → **Personal access tokens → Fine-grained → Generate new token**
→ Repository access: **Only select repositories → reel-autopilot** → Permissions: **Secrets → Read and write** → Generate → copy.

### STEP 6 — Telegram (daily preview + weekly report + error alerts)
1. Telegram lo **@BotFather** → `/newbot` → name ivvandi → **token** copy.
2. Mee kotha bot ki "hi" pampandi.
3. **@userinfobot** ki message → mee **Id** number copy (idi chat ID).

### STEP 7 — Secrets
Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | Step 3 |
| `IG_ACCESS_TOKEN` | Step 4 |
| `GH_PAT` | Step 5 |
| `TELEGRAM_BOT_TOKEN` | Step 6 token |
| `TELEGRAM_CHAT_ID` | Step 6 Id |

### STEP 8 — Superprofile (chala important)
Keyword **START** auto-DM trigger ni **"All posts / Any post & reel"** ki set cheyyandi (oka specific reel ki kaadu). Roju kotha reels vastayi kabatti.

### STEP 9 — Music (optional)
`assets/music/` lo royalty-free `.mp3` files pettandi (YouTube Audio Library / Pixabay Music free). Bot random ga oka 5 sec piece vadutundi. Lekapothe silent reels.

### STEP 10 — Test
Repo → **Actions** tab → "I understand… enable workflows" → **Reel Autopilot → Run workflow → B** → Run.
~5–15 min lo Instagram lo reel + Telegram lo preview vastundi. Taruvata roju automatic. ✅

---

## Emi marchali anukunte (`config.yaml`)
| Marchali | Ekkada |
|---|---|
| Keyword (START) | `cta_keyword` (Superprofile lo kooda same marchandi) |
| Colours | `theme` |
| Points count | `reels: A / B` |
| Video length | `video_seconds` (ippudu 5) |
| Topic worlds | `topic_categories` |
| Kotha bridge / CTA ideas | `bridge_types`, `cta_types` — add chesthe brain test chestundi |
| Banned words | `banned_words` |
| Posting time | `.github/workflows/autopilot.yml` lo `cron` (UTC time: IST − 5:30) |


## Brain ela pani chestundi (simple ga)
- Prathi reel ki **labels** save avuthayi: topic type, title style, bridge type, CTA type.
- 48 hours taruvata score chestundi. Followers perigina kuda fair ga compare chestundi (mee normal reach tho).
- **Kotha idea ni kanisam 3 sarlu** test chesaka ne winner/loser decide chestundi (okka lucky reel tho mosapovadu).
- Winners → 80% reels lo. 20% → experiments. Old formula pani cheyyakapothe automatic ga drop.
- Gemini top vs worst reels chusi **rules** raastundi → next reels ki follow avuthundi.
- Anni `brain/brain.json` lo untayi — meeru GitHub lo open chesi chudochu.
- **2–3 weeks (30–40 reels)** taruvata brain baga smart avuthundi.

## Problem vasthe
Telegram lo alert vastundi. GitHub → **Actions** → red ❌ run open chesi chudandi:
- `Instagram API ... 190` → token expire → Step 4 malli, `IG_ACCESS_TOKEN` update.
- `Gemini failed ... 429` → free limit; next run lo automatic ga pani chestundi.
- `Could not write a reel that passes quality check` → okka sari skip; next run normal.
- Free plans rules maarithe → `config.yaml` lo `text_models` lo kotha model name.
- GitHub schedule konni sarlu 10–30 min late avuthundi — normal.

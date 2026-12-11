# YOUTUBE SHORTS AUTOPILOT (separate from Instagram)

Own brain, own content, own competitors. Goal: views, likes, subscribers. Nothing is sold.

- 2 Shorts a day: 12:00 PM and 6:00 PM IST (the brain picks niche, title style, 1 or 2 photos)
- Design: 1-2 photos on top, bold title, then points. ONE still picture for 6 seconds (no zoom, no moving text)
- Posted through Buffer. If Buffer fails, the Short comes to Telegram for hand upload.
- Competitor channels: the brain reads their viral Shorts every 3 days and copies the formula (titles, hooks, angles, point style). Your picture layout never changes.
- Brain files: `youtube/brain/brain.json` (Instagram brain is separate)

## Telegram commands (shared bot)
/ytadd handle1 handle2   add competitor YouTube channels
/ytremove handle         remove one
/ytpages                 show list
/ytgoal views|likes|subs|balanced   what the YouTube brain should chase
/pause  /resume          stops ALL automation (Instagram + YouTube)

## Settings (`youtube/config.yaml`)
my_handle (your channel, no @) | competitors | niches | video_seconds | brain weights

## Numbers the brain can see
- With only YT_API_KEY (free): views, likes, comments, subscribers. Subscribers per Short are ESTIMATED.
- Extra (optional): YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN -> exact watch %, shares, subscribers per Short.

## Proven formula (from your own top Shorts: 7.2M / 4M / 1.6M views)
- Niches: daily_life, business_ideas, beliefs_traits, health_habits, hidden_secrets, psychology
- Formats: must_know, business_numbers, signs_beliefs, problems_if, self_challenge, secrets_99, do_dont
- Look "torn": photo on top, torn-paper edge, yellow title bar, 5-8 SHORT numbered lines, "Follow అవ్వండి" at the end. "classic" is kept as a control test.
- Edit `seed_rules` and `winners` in config.yaml to teach the brain more of your winners.

## Competitor formula (channels at 5-13M views, same look)
- Added formats: compare_numbers, habit_list, traits_list, couple_tips; niche: relationships
- Added looks: torn_dark (maroon page) and torn_yellow (yellow page) - same torn-paper style, more variety
- Picture ends with: "ఉపయోగపడిందా? Share చేయండి + Follow అవ్వండి"
- Never copied: sexual/adult topics, disease cures, real people's names/photos, income promises
- Add competitor channels: Telegram /ytadd handle1 handle2   (or config.yaml -> competitors)

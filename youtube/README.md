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
- NO Google key at all (free mode): your Shorts' numbers come from Buffer insights; competitors are read from YouTube's free public feed (latest 15 videos, views + likes).
- With only YT_API_KEY (free): views, likes, comments, subscribers. Subscribers per Short are ESTIMATED.
- Extra (optional): YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN -> exact watch %, shares, subscribers per Short.

"""BUFFER: free, Meta-approved way to auto-post (no Facebook developer account) + read real post stats.

Needs GitHub secret BUFFER_API_KEY (publish.buffer.com/settings/api).
Optional secret BUFFER_CHANNEL_ID (only if you have 2+ Instagram channels in Buffer).
"""
import json, os, time
from datetime import datetime, timedelta, timezone

import requests

URL = "https://api.buffer.com"
_CHANNEL = None


def buffer_ready():
    return bool(os.environ.get("BUFFER_API_KEY", "").strip())


def gql(query, variables=None):
    r = requests.post(URL, json={"query": query, "variables": variables or {}}, timeout=90,
                      headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY'].strip()}",
                               "Content-Type": "application/json"})
    try:
        data = r.json()
    except Exception:
        raise RuntimeError(f"Buffer {r.status_code}: {r.text[:300]}")
    if data.get("errors"):
        raise RuntimeError("Buffer: " + "; ".join(e.get("message", "") for e in data["errors"])[:400])
    if r.status_code >= 400:
        raise RuntimeError(f"Buffer {r.status_code}: {r.text[:300]}")
    return data["data"]


def instagram_channel():
    """Your Instagram channel id in Buffer (found automatically)."""
    global _CHANNEL
    if _CHANNEL:
        return _CHANNEL
    if os.environ.get("BUFFER_CHANNEL_ID", "").strip():
        _CHANNEL = os.environ["BUFFER_CHANNEL_ID"].strip()
        return _CHANNEL
    orgs = gql("query { account { organizations { id } } }")["account"]["organizations"]
    for o in orgs:
        chans = gql("query { channels(input: {organizationId: %s}) { id name service } }"
                    % json.dumps(o["id"]))["channels"]
        for c in chans:
            if str(c.get("service", "")).lower() == "instagram":
                _CHANNEL = c["id"]
                print(f"  Buffer Instagram channel: {c.get('name')} ({c['id']})")
                return _CHANNEL
    raise RuntimeError("No Instagram channel in Buffer. Buffer → Channels → Connect Instagram first.")


def find_channel(service, env_name):
    """Channel id of a connected service in Buffer (None if you haven't connected it)."""
    if os.environ.get(env_name, "").strip():
        return os.environ[env_name].strip()
    for o in gql("query { account { organizations { id } } }")["account"]["organizations"]:
        for c in gql("query { channels(input: {organizationId: %s}) { id name service } }" % json.dumps(o["id"]))["channels"]:
            if str(c.get("service", "")).lower() == service:
                return c["id"]
    return None


CREATE = """mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id } }
    ... on MutationError { message }
  }
}"""


def create_post(caption, assets, ig_type):
    """assets: [{"video": {"url": ...}}] or [{"image": {"url": ...}}, ...]. ig_type: "reel" or "post"."""
    return submit({"channelId": instagram_channel(), "text": caption, "schedulingType": "automatic", "assets": assets,
                   "metadata": {"instagram": {"type": ig_type, "shouldShareToFeed": True}}})


def youtube_short(title, description, video_url):
    """Same reel -> YouTube Shorts (needs your YouTube channel connected in Buffer). Returns post id or None if no channel."""
    ch = find_channel("youtube", "BUFFER_YOUTUBE_CHANNEL_ID")
    if not ch:
        return None
    last = None
    for t in (None, "short", "shorts"):          # Buffer's 'type' value: try without, then the likely names
        yt = {"title": title[:100], "privacy": "public", "categoryId": "22", "madeForKids": False,
              "notifySubscribers": True, "embeddable": True, "isAiGenerated": False}
        if t:
            yt["type"] = t
        try:
            return submit({"channelId": ch, "text": description, "schedulingType": "automatic",
                           "assets": [{"video": {"url": video_url}}], "metadata": {"youtube": yt}})
        except Exception as e:
            last = e
            print("  Buffer YouTube try failed:", str(e)[:160])
    raise RuntimeError(str(last))


def submit(base):
    due = (datetime.now(timezone.utc) + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    last = None
    for extra in ({"mode": "shareNow"}, {"mode": "customScheduled", "dueAt": due}):
        try:
            res = gql(CREATE, {"input": {**base, **extra}})["createPost"]
            if res.get("post"):
                return res["post"]["id"]
            last = res.get("message") or res
        except Exception as e:
            last = e
        print("  Buffer try failed:", str(last)[:200])
        time.sleep(3)
    raise RuntimeError(f"Buffer did not accept the post: {last}")


POST = """query {
  post(input: {id: %s}) {
    id status externalLink sentAt metricsUpdatedAt
    error { message }
    metrics { type value }
  }
}"""


def post_info(post_id):
    return gql(POST % json.dumps(post_id))["post"]

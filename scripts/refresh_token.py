"""Instagram long-lived token expires in 60 days. This refreshes it every week and
saves the new one back into GitHub Secrets automatically (needs GH_PAT secret)."""
import os, subprocess, requests

old = os.environ["IG_ACCESS_TOKEN"]
r = requests.get("https://graph.instagram.com/refresh_access_token",
                 params={"grant_type": "ig_refresh_token", "access_token": old}, timeout=60)
r.raise_for_status()
new = r.json()["access_token"]
days = r.json().get("expires_in", 0) // 86400
subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--body", new,
                "--repo", os.environ["GITHUB_REPOSITORY"]],
               check=True, env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]})
print(f"Token refreshed. Valid for {days} more days.")

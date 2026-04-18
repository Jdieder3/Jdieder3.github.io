"""SoundCloud candidate source: public discover tags.

SoundCloud closed new API registrations, so we use the public-web JSON
endpoints that soundcloud.com's own UI hits. The `client_id` is a public
value embedded in the SoundCloud JS bundle; we scrape it at runtime (or
accept it via env var). Fragile by design — isolated failures won't break
the pipeline.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
from typing import Optional

import requests

log = logging.getLogger(__name__)

TAGS = [
    "trap",
    "hyperpop",
    "ambient",
    "phonk",
    "jersey-club",
    "hardstyle",
    "jungle",
    "footwork",
    "dnb",
    "breakcore",
    "shoegaze",
    "drill",
]

CLIENT_ID_REGEX = re.compile(r'client_id:"([a-zA-Z0-9]{32})"')
SCRIPT_URL_REGEX = re.compile(r'src="(https://a-v2\.sndcdn\.com/assets/[^"]+\.js)"')


def _scrape_client_id(session: requests.Session) -> Optional[str]:
    try:
        r = session.get("https://soundcloud.com/discover", timeout=10)
        r.raise_for_status()
        scripts = SCRIPT_URL_REGEX.findall(r.text)
        for script_url in reversed(scripts):  # client_id usually in last script
            js = session.get(script_url, timeout=10).text
            m = CLIENT_ID_REGEX.search(js)
            if m:
                return m.group(1)
    except Exception as e:
        log.warning("soundcloud client_id scrape failed: %s", e)
    return None


def fetch(limit: int = 100) -> list[dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": "dieder-trending-music/0.1"})

    client_id = os.environ.get("SOUNDCLOUD_CLIENT_ID") or _scrape_client_id(session)
    if not client_id:
        log.warning("no soundcloud client_id; skipping")
        return []

    results: list[dict] = []
    per_tag = max(1, limit // len(TAGS))

    for tag in TAGS:
        try:
            r = session.get(
                "https://api-v2.soundcloud.com/search/tracks",
                params={
                    "q": f"*{tag}*",
                    "filter.genre_or_tag": tag,
                    "client_id": client_id,
                    "limit": per_tag,
                    "offset": 0,
                },
                timeout=15,
            )
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.warning("soundcloud tag %s failed: %s", tag, e)
            continue

        for t in data.get("collection", []):
            url = t.get("permalink_url")
            if not url:
                continue
            user = t.get("user") or {}
            created_at = t.get("created_at")
            try:
                created = dt.datetime.fromisoformat(created_at.replace("Z", "+00:00")) if created_at else None
            except Exception:
                created = None

            age_days = (
                max(0.5, (dt.datetime.now(dt.timezone.utc) - created).total_seconds() / 86400)
                if created
                else 30.0
            )
            playback = t.get("playback_count") or 0
            likes = t.get("likes_count") or 0
            velocity = (likes * 3 + playback) / age_days

            results.append(
                {
                    "platform": "soundcloud",
                    "source_tag": tag,
                    "url": url,
                    "artist": (user.get("username") or "").strip(),
                    "title": (t.get("title") or "").strip(),
                    "tags": [tag] + [tg.lower() for tg in (t.get("tag_list") or "").split() if tg],
                    "first_seen": (created.date().isoformat() if created else dt.date.today().isoformat()),
                    "velocity": float(velocity),
                }
            )

    log.info("soundcloud: %d candidates", len(results))
    return results

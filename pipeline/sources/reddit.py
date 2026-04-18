"""Reddit candidate source: top-of-week posts with audio links from music subs."""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
from typing import Iterable

log = logging.getLogger(__name__)

SUBREDDITS = [
    "listentothis",
    "futurebeats",
    "edmproduction",
    "outrun",
    "vaporwave",
    "witchhouse",
    "deconstructedclub",
    "experimentalmusic",
]

AUDIO_HOST_PATTERN = re.compile(
    r"(soundcloud\.com|bandcamp\.com|youtube\.com|youtu\.be|vimeo\.com)",
    re.IGNORECASE,
)

TITLE_SPLIT = re.compile(r"\s*[-–—]\s*")


def _parse_artist_title(post_title: str) -> tuple[str, str]:
    # Reddit music subs conventionally format as "Artist - Title [genre] (year)".
    cleaned = re.sub(r"\[[^\]]*\]|\([^\)]*\)", "", post_title).strip()
    parts = TITLE_SPLIT.split(cleaned, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return "", cleaned


def _extract_tags(post_title: str) -> list[str]:
    return [t.strip().lower() for t in re.findall(r"\[([^\]]+)\]", post_title) if t.strip()]


def fetch(limit: int = 100) -> list[dict]:
    try:
        import praw
    except ImportError:
        log.warning("praw not installed; skipping reddit source")
        return []

    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    user_agent = os.environ.get("REDDIT_USER_AGENT", "dieder-trending-music/0.1")

    if not client_id or not client_secret:
        log.warning("REDDIT_CLIENT_ID/SECRET not set; skipping reddit source")
        return []

    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent=user_agent,
        check_for_async=False,
    )
    reddit.read_only = True

    results: list[dict] = []
    per_sub = max(1, limit // len(SUBREDDITS))

    for sub_name in SUBREDDITS:
        try:
            subreddit = reddit.subreddit(sub_name)
            for post in subreddit.top(time_filter="week", limit=per_sub):
                if not post.url or not AUDIO_HOST_PATTERN.search(post.url):
                    continue
                artist, title = _parse_artist_title(post.title)
                created = dt.datetime.fromtimestamp(post.created_utc, tz=dt.timezone.utc)
                age_days = max(0.5, (dt.datetime.now(dt.timezone.utc) - created).total_seconds() / 86400)
                velocity = post.score / age_days
                results.append(
                    {
                        "platform": "reddit",
                        "source_sub": sub_name,
                        "url": post.url,
                        "artist": artist,
                        "title": title,
                        "tags": _extract_tags(post.title) + [sub_name],
                        "first_seen": created.date().isoformat(),
                        "velocity": float(velocity),
                    }
                )
        except Exception as e:  # isolate per-sub failures
            log.warning("reddit sub %s failed: %s", sub_name, e)
            continue

    log.info("reddit: %d candidates", len(results))
    return results

"""Bandcamp candidate source: discover pages (public JSON, no auth)."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Iterable

import requests

log = logging.getLogger(__name__)

DISCOVER_URL = "https://bandcamp.com/api/discover/3/get_web"

# Niche-ish genres we want to sample. Bandcamp's "all" genre returns mainstream
# releases; picking a spread of micro-genres keeps the candidate pool niche.
GENRES = [
    "electronic",
    "experimental",
    "ambient",
    "hip-hop-rap",
    "punk",
    "metal",
    "jazz",
    "folk",
    "rnb-soul",
    "latin",
]

# Bandcamp sort options: pop, rec (recent), new, hot, top, rand.
SORTS = ["new", "rec"]


def _velocity_from_release(release_date_epoch: float | None) -> float:
    if not release_date_epoch:
        return 1.0
    released = dt.datetime.fromtimestamp(release_date_epoch, tz=dt.timezone.utc)
    age_days = max(0.5, (dt.datetime.now(dt.timezone.utc) - released).total_seconds() / 86400)
    # Freshness-weighted velocity: newer releases rank higher.
    return 30.0 / age_days


def _fetch_page(genre: str, sort: str, page: int, session: requests.Session) -> list[dict]:
    params = {
        "g": genre,
        "s": sort,
        "p": page,
        "gn": 0,
        "f": "all",
        "w": 0,
    }
    r = session.get(DISCOVER_URL, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    return data.get("items", []) or []


def fetch(limit: int = 100) -> list[dict]:
    session = requests.Session()
    session.headers.update({"User-Agent": "dieder-trending-music/0.1"})

    results: list[dict] = []
    per_combo = max(1, limit // (len(GENRES) * len(SORTS)))

    for genre in GENRES:
        for sort in SORTS:
            try:
                items = _fetch_page(genre, sort, page=0, session=session)
            except Exception as e:
                log.warning("bandcamp %s/%s failed: %s", genre, sort, e)
                continue

            for item in items[:per_combo]:
                url = item.get("item_url") or item.get("tralbum_url")
                if not url:
                    continue
                artist = (item.get("band_name") or "").strip()
                title = (item.get("primary_text") or item.get("title") or "").strip()
                release_epoch = item.get("publish_date") or item.get("release_date")
                first_seen = (
                    dt.datetime.fromtimestamp(release_epoch, tz=dt.timezone.utc).date().isoformat()
                    if release_epoch
                    else dt.date.today().isoformat()
                )
                results.append(
                    {
                        "platform": "bandcamp",
                        "source_genre": genre,
                        "url": url,
                        "artist": artist,
                        "title": title,
                        "tags": [genre],
                        "first_seen": first_seen,
                        "velocity": _velocity_from_release(release_epoch),
                    }
                )

    log.info("bandcamp: %d candidates", len(results))
    return results

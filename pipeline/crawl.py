"""Orchestrate source crawlers, dedupe, and merge with the persistent catalog."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
from pathlib import Path

from sources import fetch_bandcamp, fetch_hypemachine, fetch_reddit, fetch_soundcloud

log = logging.getLogger(__name__)


def _track_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def _normalize(candidate: dict) -> dict:
    return {
        "id": _track_id(candidate["url"]),
        "platform": candidate.get("platform", "unknown"),
        "url": candidate["url"],
        "artist": candidate.get("artist", "") or "",
        "title": candidate.get("title", "") or "",
        "tags": sorted({t.lower() for t in (candidate.get("tags") or []) if t}),
        "first_seen": candidate.get("first_seen") or dt.date.today().isoformat(),
        "velocity": float(candidate.get("velocity") or 0.0),
        "source_meta": {
            k: v for k, v in candidate.items() if k.startswith("source_")
        },
    }


def crawl(tracks_path: Path, per_source_limit: int = 120) -> list[dict]:
    """Run all sources, merge into the tracks catalog, return the updated catalog.

    Existing tracks keep their id/first_seen; only velocity is refreshed if a
    source re-reports them. New tracks are appended.
    """
    tracks_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict] = {}
    if tracks_path.exists():
        for t in json.loads(tracks_path.read_text()):
            existing[t["id"]] = t

    candidates: list[dict] = []
    for fn, name in [
        (fetch_reddit, "reddit"),
        (fetch_bandcamp, "bandcamp"),
        (fetch_hypemachine, "hypemachine"),
        (fetch_soundcloud, "soundcloud"),
    ]:
        try:
            candidates.extend(fn(limit=per_source_limit))
        except Exception as e:
            log.warning("source %s raised: %s", name, e)

    today = dt.date.today().isoformat()
    for raw in candidates:
        norm = _normalize(raw)
        prev = existing.get(norm["id"])
        if prev:
            # Keep original first_seen; refresh velocity (use max to reward re-occurrence).
            norm["first_seen"] = prev.get("first_seen", norm["first_seen"])
            norm["velocity"] = max(prev.get("velocity", 0.0), norm["velocity"])
            # Preserve features if we already computed them.
            if "features" in prev:
                norm["features"] = prev["features"]
            norm["last_seen"] = today
        else:
            norm["last_seen"] = today
        existing[norm["id"]] = norm

    merged = list(existing.values())
    tracks_path.write_text(json.dumps(merged, separators=(",", ":"), sort_keys=True))
    log.info("crawl: catalog now %d tracks (added/refreshed %d)", len(merged), len(candidates))
    return merged

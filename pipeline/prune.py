"""Drop stale tracks and old history snapshots to keep the repo lean."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

TRACK_TTL_DAYS = 60
HISTORY_TTL_DAYS = 90


def _date_or_none(s: str | None) -> dt.date | None:
    if not s:
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def prune_tracks(tracks_path: Path) -> int:
    if not tracks_path.exists():
        return 0
    tracks = json.loads(tracks_path.read_text())
    cutoff = dt.date.today() - dt.timedelta(days=TRACK_TTL_DAYS)
    kept = []
    for t in tracks:
        ref = _date_or_none(t.get("last_seen")) or _date_or_none(t.get("first_seen"))
        if ref and ref >= cutoff:
            kept.append(t)
    dropped = len(tracks) - len(kept)
    tracks_path.write_text(json.dumps(kept, separators=(",", ":"), sort_keys=True))
    log.info("prune_tracks: kept %d, dropped %d", len(kept), dropped)
    return dropped


def prune_history(history_dir: Path) -> int:
    if not history_dir.exists():
        return 0
    cutoff = dt.date.today() - dt.timedelta(days=HISTORY_TTL_DAYS)
    dropped = 0
    for f in history_dir.glob("*.json"):
        d = _date_or_none(f.stem)
        if d and d < cutoff:
            f.unlink()
            dropped += 1
    log.info("prune_history: dropped %d snapshots", dropped)
    return dropped

"""Score cluster growth, generate style descriptors, and emit output JSON."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from statistics import median

log = logging.getLogger(__name__)

HISTORY_DAYS_RECENT = 7
HISTORY_DAYS_PRIOR = 30
RECENCY_BONUS_DAYS = 14  # clusters older than this get a stability bonus
MAX_CLUSTER_SIZE_PENALTY = 40  # clusters above this size are already "too big"


# ----- style descriptor --------------------------------------------------------

TEMPO_BUCKETS = [
    (0, 75, "downtempo"),
    (75, 95, "slow"),
    (95, 115, "mid"),
    (115, 130, "house"),
    (130, 145, "club"),
    (145, 165, "dnb"),
    (165, 999, "fast"),
]


def _tempo_label(bpm: float) -> str:
    for lo, hi, label in TEMPO_BUCKETS:
        if lo <= bpm < hi:
            return f"{int(round(bpm))}bpm {label}"
    return f"{int(round(bpm))}bpm"


def _brightness_label(spec_centroid: float) -> str:
    # Typical spectral centroid range: ~500 (dark) to ~4500 (bright) Hz.
    if spec_centroid < 1200:
        return "dark"
    if spec_centroid < 2400:
        return "warm"
    if spec_centroid < 3400:
        return "bright"
    return "piercing"


def _energy_label(rms_mean: float) -> str:
    if rms_mean < 0.03:
        return "hushed"
    if rms_mean < 0.08:
        return "mellow"
    if rms_mean < 0.18:
        return "driving"
    return "pummeling"


def _texture_label(mfcc_std_avg: float) -> str:
    if mfcc_std_avg < 25:
        return "clean"
    if mfcc_std_avg < 45:
        return "layered"
    if mfcc_std_avg < 70:
        return "gritty"
    return "atmospheric"


def _rhythm_label(onset_rate: float) -> str:
    if onset_rate < 1.5:
        return "sparse"
    if onset_rate < 3.5:
        return "steady"
    if onset_rate < 6.0:
        return "busy"
    return "frantic"


def style_descriptor(feature_centroid: dict) -> str:
    tempo = float(feature_centroid.get("tempo", 0.0))
    centroid = float(feature_centroid.get("spec_centroid", 0.0))
    rms = float(feature_centroid.get("rms_mean", 0.0))
    onset_rate = float(feature_centroid.get("onset_rate", 0.0))
    mfcc_stds = [float(feature_centroid.get(f"mfcc{i}_std", 0.0)) for i in range(13)]
    mfcc_std_avg = sum(mfcc_stds) / max(1, len(mfcc_stds))

    parts = [
        _tempo_label(tempo),
        _brightness_label(centroid),
        _energy_label(rms),
        _texture_label(mfcc_std_avg),
        _rhythm_label(onset_rate),
    ]
    return " · ".join(parts)


# ----- growth scoring ---------------------------------------------------------

def _load_history(history_dir: Path) -> dict[str, dict[str, int]]:
    """Returns {date_iso: {cluster_id: member_count}}."""
    out: dict[str, dict[str, int]] = {}
    if not history_dir.exists():
        return out
    for p in sorted(history_dir.glob("*.json")):
        try:
            out[p.stem] = json.loads(p.read_text())
        except Exception as e:
            log.warning("history %s unreadable: %s", p, e)
    return out


def _growth_score(
    cid: str,
    current_size: int,
    history: dict[str, dict[str, int]],
    today: dt.date,
) -> tuple[float, list[int]]:
    recent_sizes: list[int] = []
    prior_sizes: list[int] = []
    for date_iso, snap in history.items():
        try:
            d = dt.date.fromisoformat(date_iso)
        except ValueError:
            continue
        size = snap.get(cid, 0)
        age = (today - d).days
        if 0 <= age <= HISTORY_DAYS_RECENT:
            recent_sizes.append(size)
        elif HISTORY_DAYS_RECENT < age <= HISTORY_DAYS_PRIOR:
            prior_sizes.append(size)

    series = [snap.get(cid, 0) for _, snap in sorted(history.items())][-30:]
    series.append(current_size)

    recent = median(recent_sizes) if recent_sizes else current_size
    prior = median(prior_sizes) if prior_sizes else 1.0
    if prior <= 0:
        prior = 0.5

    growth = (recent + 1) / (prior + 1)

    age_days = _cluster_age_days(cid, history, today)
    recency_bonus = min(1.0, age_days / RECENCY_BONUS_DAYS) if age_days > 0 else 0.3

    niche_penalty = 1.0 if current_size <= MAX_CLUSTER_SIZE_PENALTY else (
        MAX_CLUSTER_SIZE_PENALTY / current_size
    )

    score = growth * recency_bonus * niche_penalty
    return float(score), series


def _cluster_age_days(cid: str, history: dict[str, dict[str, int]], today: dt.date) -> int:
    earliest: dt.date | None = None
    for date_iso, snap in history.items():
        if cid in snap and snap[cid] > 0:
            try:
                d = dt.date.fromisoformat(date_iso)
            except ValueError:
                continue
            if earliest is None or d < earliest:
                earliest = d
    if earliest is None:
        return 0
    return (today - earliest).days


# ----- main entry --------------------------------------------------------------

def score_and_write(
    clusters_info: dict,
    tracks: list[dict],
    data_dir: Path,
    top_k: int = 20,
) -> None:
    """Compute growth scores, write data/trends.json and data/clusters/{id}.json,
    and append today's snapshot to data/history/.
    """
    today = dt.date.today()
    history_dir = data_dir / "history"
    clusters_dir = data_dir / "clusters"
    clusters_dir.mkdir(parents=True, exist_ok=True)
    history_dir.mkdir(parents=True, exist_ok=True)

    # Append today's snapshot (sizes per cluster).
    snapshot = {cid: len(info["members"]) for cid, info in clusters_info["clusters"].items()}
    (history_dir / f"{today.isoformat()}.json").write_text(
        json.dumps(snapshot, separators=(",", ":"), sort_keys=True)
    )

    history = _load_history(history_dir)
    track_by_id = {t["id"]: t for t in tracks}

    ranked: list[dict] = []
    for cid, info in clusters_info["clusters"].items():
        members_full = [track_by_id[tid] for tid in info["members"] if tid in track_by_id]
        size = len(members_full)
        score, series = _growth_score(cid, size, history, today)
        descriptor = style_descriptor(info["feature_centroid"])
        representatives = sorted(members_full, key=lambda t: t.get("velocity", 0.0), reverse=True)[:3]

        # Per-cluster detail file.
        detail = {
            "id": cid,
            "descriptor": descriptor,
            "size": size,
            "growth_score": score,
            "size_series": series,
            "feature_centroid": info["feature_centroid"],
            "embedding_centroid": info["embedding_centroid"],
            "tracks": [
                {
                    "id": t["id"],
                    "artist": t.get("artist"),
                    "title": t.get("title"),
                    "url": t.get("url"),
                    "platform": t.get("platform"),
                    "tags": t.get("tags"),
                    "velocity": t.get("velocity"),
                    "first_seen": t.get("first_seen"),
                    "embedding": clusters_info["embeddings"].get(t["id"], [0, 0]),
                }
                for t in members_full
            ],
            "updated": today.isoformat(),
        }
        (clusters_dir / f"{cid}.json").write_text(
            json.dumps(detail, separators=(",", ":"), sort_keys=True)
        )

        ranked.append(
            {
                "id": cid,
                "descriptor": descriptor,
                "size": size,
                "growth_score": score,
                "size_series": series,
                "representatives": [
                    {
                        "artist": t.get("artist"),
                        "title": t.get("title"),
                        "url": t.get("url"),
                        "platform": t.get("platform"),
                    }
                    for t in representatives
                ],
            }
        )

    ranked.sort(key=lambda c: c["growth_score"], reverse=True)

    (data_dir / "trends.json").write_text(
        json.dumps(
            {
                "updated": today.isoformat(),
                "total_clusters": len(ranked),
                "total_tracks_with_features": sum(
                    1 for t in tracks if isinstance(t.get("features"), dict)
                ),
                "clusters": ranked[:top_k],
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    log.info("trend: wrote %d ranked clusters (top %d published)", len(ranked), min(top_k, len(ranked)))

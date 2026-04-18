"""End-to-end pipeline: prune → crawl → features → cluster → trend → write JSON."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

# Local imports (run.py is invoked from pipeline/).
sys.path.insert(0, str(Path(__file__).parent))

from cluster import cluster_tracks
from crawl import crawl
from features import ensure_features
from prune import prune_history, prune_tracks
from trend import score_and_write


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=str(Path(__file__).parent.parent))
    parser.add_argument("--max-new-features", type=int, default=int(os.environ.get("MAX_NEW_FEATURES", 150)))
    parser.add_argument("--per-source-limit", type=int, default=int(os.environ.get("PER_SOURCE_LIMIT", 120)))
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--skip-features", action="store_true",
                        help="Skip audio feature extraction (useful for quick iteration).")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger("run")

    repo_root = Path(args.repo_root).resolve()
    data_dir = repo_root / "data"
    pipeline_state_dir = repo_root / "pipeline" / "_state"
    pipeline_state_dir.mkdir(parents=True, exist_ok=True)
    tracks_path = data_dir / "tracks.json"

    log.info("== prune ==")
    prune_tracks(tracks_path)
    prune_history(data_dir / "history")

    log.info("== crawl ==")
    tracks = crawl(tracks_path, per_source_limit=args.per_source_limit)

    if not args.skip_features:
        log.info("== features ==")
        ensure_features(tracks, max_new=args.max_new_features)
        # Persist features immediately in case later steps fail.
        tracks_path.write_text(json.dumps(tracks, separators=(",", ":"), sort_keys=True))
    else:
        log.info("== features skipped ==")

    log.info("== cluster ==")
    clusters_info = cluster_tracks(tracks, pipeline_state_dir / "prev_centroids.json")

    # Save the cluster_id writes back onto tracks.
    tracks_path.write_text(json.dumps(tracks, separators=(",", ":"), sort_keys=True))

    log.info("== trend ==")
    score_and_write(clusters_info, tracks, data_dir, top_k=args.top_k)

    log.info("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

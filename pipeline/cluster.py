"""UMAP + HDBSCAN clustering with persistent cluster IDs across runs."""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Optional

import numpy as np

from features import FEATURE_NAMES

log = logging.getLogger(__name__)

MIN_CLUSTER_SIZE = 5
UMAP_COMPONENTS = 8
CENTROID_MATCH_THRESHOLD = 0.85  # cosine similarity


def _feature_matrix(tracks: list[dict]) -> tuple[np.ndarray, list[dict]]:
    usable = [t for t in tracks if isinstance(t.get("features"), dict)]
    if not usable:
        return np.zeros((0, len(FEATURE_NAMES))), []
    rows = []
    for t in usable:
        f = t["features"]
        rows.append([float(f.get(name, 0.0)) for name in FEATURE_NAMES])
    return np.asarray(rows, dtype=np.float64), usable


def _standardize(x: np.ndarray) -> np.ndarray:
    mu = x.mean(axis=0, keepdims=True)
    sd = x.std(axis=0, keepdims=True)
    sd[sd < 1e-9] = 1.0
    return (x - mu) / sd


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _match_previous_ids(
    new_centroids: dict[int, np.ndarray],
    previous: dict[str, list[float]],
) -> dict[int, str]:
    """Map new local labels → persistent UUIDs via centroid similarity."""
    mapping: dict[int, str] = {}
    used_prev_ids: set[str] = set()
    prev_items = [(pid, np.asarray(vec)) for pid, vec in previous.items()]

    for label, centroid in new_centroids.items():
        best_id: Optional[str] = None
        best_sim = CENTROID_MATCH_THRESHOLD
        for pid, pvec in prev_items:
            if pid in used_prev_ids:
                continue
            sim = _cosine_sim(centroid, pvec)
            if sim >= best_sim:
                best_sim = sim
                best_id = pid
        if best_id:
            mapping[label] = best_id
            used_prev_ids.add(best_id)
        else:
            mapping[label] = uuid.uuid4().hex[:12]
    return mapping


def cluster_tracks(
    tracks: list[dict],
    previous_centroids_path: Path,
) -> dict:
    """Cluster tracks by features. Returns a summary dict and mutates tracks to
    attach `cluster_id`.

    Returns: {
        "clusters": {cluster_id: {"embedding_centroid": [...], "feature_centroid": [...], "members": [track_id,...]}},
        "embeddings": {track_id: [x, y]},  # 2D projection for visualisation
    }
    """
    try:
        import umap
        import hdbscan
    except ImportError:
        log.error("umap-learn and hdbscan are required")
        return {"clusters": {}, "embeddings": {}}

    X, usable = _feature_matrix(tracks)
    if len(usable) < MIN_CLUSTER_SIZE:
        log.warning("cluster: only %d tracks with features; skipping", len(usable))
        return {"clusters": {}, "embeddings": {}}

    Xs = _standardize(X)

    n_samples = Xs.shape[0]
    n_components = min(UMAP_COMPONENTS, max(2, n_samples - 2))
    reducer = umap.UMAP(
        n_components=n_components,
        n_neighbors=min(15, max(2, n_samples - 1)),
        min_dist=0.0,
        metric="euclidean",
        random_state=42,
    )
    embedding = reducer.fit_transform(Xs)

    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=MIN_CLUSTER_SIZE,
        min_samples=2,
        metric="euclidean",
        cluster_selection_method="eom",
    )
    labels = clusterer.fit_predict(embedding)

    # Compute per-cluster centroids in feature space (for descriptors) and
    # embedding space (for persistent-id matching + visualisation).
    unique_labels = sorted(set(int(l) for l in labels) - {-1})
    feature_centroids: dict[int, np.ndarray] = {}
    embedding_centroids: dict[int, np.ndarray] = {}
    members: dict[int, list[str]] = {}
    for label in unique_labels:
        mask = labels == label
        feature_centroids[label] = X[mask].mean(axis=0)  # un-standardized for readable descriptors
        embedding_centroids[label] = embedding[mask].mean(axis=0)
        members[label] = [usable[i]["id"] for i in np.where(mask)[0]]

    # Persistent ID matching.
    previous: dict[str, list[float]] = {}
    if previous_centroids_path.exists():
        try:
            previous = json.loads(previous_centroids_path.read_text())
        except Exception as e:
            log.warning("failed to read previous centroids: %s", e)

    id_map = _match_previous_ids(embedding_centroids, previous)

    # Build output + write back cluster_ids onto tracks.
    track_by_id = {t["id"]: t for t in tracks}
    for t in tracks:
        t.pop("cluster_id", None)  # clear stale

    clusters_out: dict[str, dict] = {}
    for label in unique_labels:
        cid = id_map[label]
        clusters_out[cid] = {
            "embedding_centroid": embedding_centroids[label].tolist(),
            "feature_centroid": dict(zip(FEATURE_NAMES, feature_centroids[label].tolist())),
            "members": members[label],
        }
        for tid in members[label]:
            if tid in track_by_id:
                track_by_id[tid]["cluster_id"] = cid

    # 2D projection for scatter visualisation (derived from full embedding).
    if embedding.shape[1] >= 2:
        twoD = embedding[:, :2]
    else:
        twoD = np.column_stack([embedding[:, 0], np.zeros(n_samples)])
    embeddings_out = {usable[i]["id"]: [float(twoD[i, 0]), float(twoD[i, 1])] for i in range(n_samples)}

    # Persist centroids for next run.
    previous_centroids_path.parent.mkdir(parents=True, exist_ok=True)
    previous_centroids_path.write_text(
        json.dumps({cid: c["embedding_centroid"] for cid, c in clusters_out.items()},
                   separators=(",", ":"))
    )

    noise = int((labels == -1).sum())
    log.info("cluster: %d clusters, %d noise, %d matched to previous",
             len(clusters_out), noise,
             sum(1 for l, cid in id_map.items() if cid in previous))
    return {"clusters": clusters_out, "embeddings": embeddings_out}

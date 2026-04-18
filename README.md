# dieder/sounds

A daily-updated map of **emerging sonic styles** in underground music — detected *before* they cross over. Live at [dieder.me](https://dieder.me).

It works by:

1. Crawling niche platforms — Bandcamp discover, Reddit music subs, Hype Machine, SoundCloud — for rising tracks.
2. Downloading a 30-second preview of each and extracting a ~65-dim audio feature vector with `librosa` (tempo, spectral shape, MFCCs, chroma…).
3. Clustering the rolling 60-day track catalog with UMAP + HDBSCAN. Cluster IDs persist across runs via centroid matching, so each cluster gets a growth trajectory.
4. Ranking clusters by `(recent growth) × (recency stability) × (niche penalty)` — rewarding small-but-accelerating sonic spaces.
5. Publishing `data/trends.json` and per-cluster detail JSONs, which the static site reads directly.

No secrets ship to the browser. Everything runs in a GitHub Actions cron job.

## Architecture

```
┌─────────────────────────── daily cron ───────────────────────────┐
│  pipeline/run.py                                                 │
│    ├── prune   (drops tracks >60d, history >90d)                 │
│    ├── crawl   (reddit, bandcamp, hypem, soundcloud)             │
│    ├── features(yt-dlp + librosa on 30s previews)                │
│    ├── cluster (UMAP → HDBSCAN → persistent-id match)            │
│    └── trend   (growth score + style descriptor + write JSON)    │
│                                                                  │
│  writes data/trends.json + data/clusters/{id}.json,              │
│  commits back to this repo.                                      │
└──────────────────────────────────────────────────────────────────┘
            │
            ▼  (GitHub Pages serves the repo)
┌─────────────────── static site (vanilla JS) ────────────────────┐
│  index.html → app.js fetches data/trends.json                    │
│  cluster.html?id=… → cluster.js fetches data/clusters/{id}.json │
└──────────────────────────────────────────────────────────────────┘
```

## Secrets (repo → Settings → Secrets and variables → Actions)

| Name | Required? | How to get it |
|---|---|---|
| `REDDIT_CLIENT_ID` | recommended | https://www.reddit.com/prefs/apps → create "script" app |
| `REDDIT_CLIENT_SECRET` | recommended | same page |
| `REDDIT_USER_AGENT` | recommended | any string, e.g. `dieder-trending-music/0.1 by u/yourhandle` |
| `SOUNDCLOUD_CLIENT_ID` | optional | if absent, the pipeline scrapes a public id from SoundCloud's web bundle |

Without Reddit secrets, the Reddit source is skipped (Bandcamp + Hype Machine + SoundCloud still work).

## Running locally

```bash
cd pipeline
pip install -r requirements.txt
# quick smoke test with no audio analysis:
python run.py --skip-features --per-source-limit 20
# full run (needs ffmpeg installed):
python run.py --max-new-features 30
# then serve the site:
cd .. && python -m http.server 8000
# open http://localhost:8000
```

## Cold start

Growth scoring relies on historical daily snapshots in `data/history/`. Until ~14 runs have accumulated, growth scores lean on the `recency_bonus` fallback and should not be trusted. The site shows clusters as soon as feature extraction yields enough samples (≥ 5 per cluster), but ranking stabilizes after two weeks of cron runs.

## Tuning

- `pipeline/cluster.py` — `MIN_CLUSTER_SIZE`, `CENTROID_MATCH_THRESHOLD`, UMAP params.
- `pipeline/trend.py` — `HISTORY_DAYS_RECENT`, `HISTORY_DAYS_PRIOR`, tempo/energy buckets for descriptors.
- `pipeline/sources/*.py` — which subreddits / tags / genres to sample.
- `.github/workflows/detect-trends.yml` — cron schedule, per-run track cap.

## Notes

This is a personal research project. It fetches 30-second previews of publicly-listed tracks for offline audio analysis, stores only numeric feature vectors (never audio), and is not monetized. If you're a platform operator and want this source to stop crawling you, open an issue.

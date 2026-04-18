"""Fetch 30s audio previews via yt-dlp and extract librosa audio features."""
from __future__ import annotations

import logging
import random
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np

log = logging.getLogger(__name__)

PREVIEW_SECONDS = 30
SAMPLE_RATE = 22050

FEATURE_NAMES: list[str] = (
    ["tempo", "tempo_std", "rms_mean", "rms_std", "zcr_mean", "zcr_std",
     "spec_centroid", "spec_bandwidth", "spec_rolloff", "spec_contrast",
     "onset_rate"]
    + [f"mfcc{i}_mean" for i in range(13)]
    + [f"mfcc{i}_std" for i in range(13)]
    + [f"chroma{i}" for i in range(12)]
)


def _download_preview(url: str, out_dir: Path, timeout: int = 90) -> Optional[Path]:
    """Use yt-dlp to grab the first PREVIEW_SECONDS of audio."""
    out_tmpl = str(out_dir / "preview.%(ext)s")
    cmd = [
        "yt-dlp",
        "--quiet", "--no-warnings",
        "--no-playlist",
        "-x", "--audio-format", "wav",
        "--audio-quality", "5",
        "--postprocessor-args", f"-t {PREVIEW_SECONDS}",
        "-o", out_tmpl,
        url,
    ]
    try:
        subprocess.run(cmd, check=True, timeout=timeout, capture_output=True)
    except subprocess.CalledProcessError as e:
        log.debug("yt-dlp failed for %s: %s", url, e.stderr.decode("utf-8", "replace")[:200])
        return None
    except subprocess.TimeoutExpired:
        log.debug("yt-dlp timeout for %s", url)
        return None
    except FileNotFoundError:
        log.error("yt-dlp not on PATH")
        return None

    wavs = list(out_dir.glob("preview.*"))
    return wavs[0] if wavs else None


def _analyze(audio_path: Path) -> Optional[dict]:
    try:
        import librosa
    except ImportError:
        log.error("librosa not installed")
        return None

    try:
        y, sr = librosa.load(str(audio_path), sr=SAMPLE_RATE, mono=True, duration=PREVIEW_SECONDS)
    except Exception as e:
        log.debug("librosa load failed: %s", e)
        return None

    if y.size < SAMPLE_RATE:  # less than 1s of audio — give up
        return None

    hop = 512

    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    tempo_frames = librosa.feature.tempo(onset_envelope=onset_env, sr=sr, aggregate=None)
    tempo = float(np.median(tempo_frames)) if tempo_frames.size else 0.0
    tempo_std = float(np.std(tempo_frames)) if tempo_frames.size else 0.0

    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    zcr = librosa.feature.zero_crossing_rate(y, hop_length=hop)[0]
    spec_centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    spec_bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr, hop_length=hop)[0]
    spec_rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr, hop_length=hop)[0]
    spec_contrast = librosa.feature.spectral_contrast(y=y, sr=sr, hop_length=hop).mean(axis=0)
    onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, hop_length=hop)
    onset_rate = float(len(onsets) / PREVIEW_SECONDS)

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, hop_length=hop)
    mfcc_means = mfcc.mean(axis=1)
    mfcc_stds = mfcc.std(axis=1)

    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop).mean(axis=1)

    values = [
        tempo, tempo_std,
        float(rms.mean()), float(rms.std()),
        float(zcr.mean()), float(zcr.std()),
        float(spec_centroid.mean()), float(spec_bandwidth.mean()),
        float(spec_rolloff.mean()), float(spec_contrast.mean()),
        onset_rate,
    ] + [float(v) for v in mfcc_means] + [float(v) for v in mfcc_stds] + [float(v) for v in chroma]

    return dict(zip(FEATURE_NAMES, values))


def extract_for(track: dict) -> Optional[dict]:
    """Returns a feature dict or None on failure. Non-destructive."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        audio = _download_preview(track["url"], td_path)
        if not audio:
            return None
        return _analyze(audio)


def ensure_features(tracks: list[dict], max_new: int = 150) -> int:
    """Extract features for up to `max_new` tracks missing them. Mutates tracks in place.

    Returns the number of tracks for which features were successfully extracted.
    """
    missing = [t for t in tracks if "features" not in t]
    if not missing:
        return 0

    # Prioritize higher-velocity tracks so we spend the budget on signal.
    missing.sort(key=lambda t: t.get("velocity", 0.0), reverse=True)
    target = missing[:max_new]

    succeeded = 0
    for i, track in enumerate(target, 1):
        log.info("features [%d/%d] %s - %s", i, len(target), track.get("artist"), track.get("title"))
        feats = extract_for(track)
        if feats is not None:
            track["features"] = feats
            succeeded += 1
        else:
            track["features_failed"] = True  # don't retry next run
        time.sleep(random.uniform(0.8, 2.0))  # polite jitter

    log.info("features: extracted %d/%d", succeeded, len(target))
    return succeeded

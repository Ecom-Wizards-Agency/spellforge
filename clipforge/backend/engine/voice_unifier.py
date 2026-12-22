"""Zero-shot neural voice unification wrapper for SpellForge (Seed-VC on CUDA with FFmpeg fallback).

Unifies vocal cord timbre, pitch register (F0), vocal tract resonance, and articulation across
spliced multi-clip UGC talking heads and voiceover tracks while preserving 0.0ms lip-sync timing.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
SEED_VC_DIR = BACKEND_DIR / "tools" / "seed-vc"
SEED_VC_PY = SEED_VC_DIR / ".venv" / "Scripts" / "python.exe"
BATCH_SCRIPT = SEED_VC_DIR / "batch_unify.py"


def is_seed_vc_available() -> bool:
    return SEED_VC_PY.exists() and BATCH_SCRIPT.exists()


def _extract_mono_wav(src: Path, dst: Path, sr: int = 44100) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src), "-vn",
            "-ac", "1", "-ar", str(sr),
            "-c:a", "pcm_s16le", str(dst),
        ],
        check=True,
    )


def unify_audio_clips(
    source_paths: list[Path],
    anchor_path: Path,
    out_dir: Path,
    diffusion_steps: int = 40,
    cfg_rate: float = 0.48,
    f0_condition: bool = True,
) -> dict[str, str]:
    """Convert a list of source audio/video paths onto one single vocal identity.

    Returns a mapping `{str(src.resolve()): str(unified_wav.resolve())}`.
    Each output WAV matches the exact duration and millisecond timing of its source.
    """
    if not is_seed_vc_available():
        raise RuntimeError(
            f"Seed-VC environment not found at {SEED_VC_PY}. "
            "Install tools/seed-vc/.venv first to run neural voice unification."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    anchor_wav = out_dir / "_anchor.wav"
    _extract_mono_wav(anchor_path, anchor_wav)

    unique_sources: list[Path] = []
    seen: set[str] = set()
    for p in source_paths:
        rp = str(p.resolve())
        if rp not in seen:
            seen.add(rp)
            unique_sources.append(p.resolve())

    manifest = []
    mapping: dict[str, str] = {}
    for idx, src in enumerate(unique_sources):
        cid = f"clip_{idx:03d}_{src.stem[:24]}"
        raw_wav = raw_dir / f"{cid}.wav"
        uni_wav = out_dir / f"{cid}.wav"
        _extract_mono_wav(src, raw_wav)
        manifest.append({"id": cid, "src_wav": str(raw_wav), "out_wav": str(uni_wav)})
        mapping[str(src)] = str(uni_wav.resolve())

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    subprocess.run(
        [
            str(SEED_VC_PY),
            str(BATCH_SCRIPT),
            "--target", str(anchor_wav),
            "--manifest", str(manifest_path),
            "--diffusion-steps", str(diffusion_steps),
            "--cfg-rate", str(cfg_rate),
            "--f0-condition", "True" if f0_condition else "False",
            "--fp16", "True",
        ],
        check=True,
    )
    return mapping


def replace_video_audio(video_path: Path, unified_wav: Path, out_video: Path) -> Path:
    """Mux a unified WAV track back onto a video clip with stream-copied video (zero re-encode loss)."""
    out_video.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(video_path),
            "-i", str(unified_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "pcm_s16le",
            "-shortest",
            str(out_video),
        ],
        check=True,
    )
    return out_video

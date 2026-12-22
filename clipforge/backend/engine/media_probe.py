"""FFmpeg / FFprobe media inspection, waveform extraction, and thumbnails."""

from pathlib import Path
import json
import struct
import subprocess
import numpy as np


def _run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def probe_media(file_path: str | Path) -> dict:
    """Return duration, resolution, fps, and stream info for video/audio."""
    path = str(file_path)
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        path,
    ]
    res = _run_cmd(cmd)
    if res.returncode != 0:
        return {
            "duration": 0.0,
            "width": 0,
            "height": 0,
            "fps": 30.0,
            "has_video": False,
            "has_audio": False,
        }

    data = json.loads(res.stdout.decode("utf-8", errors="replace") or "{}")
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    duration = float(fmt.get("duration") or 0.0)
    width = 0
    height = 0
    fps = 30.0
    has_video = False
    has_audio = False

    for st in streams:
        codec_type = st.get("codec_type")
        if codec_type == "video" and not has_video:
            # Skip attached cover art pictures
            if st.get("disposition", {}).get("attached_pic") == 1:
                continue
            has_video = True
            width = int(st.get("width") or 0)
            height = int(st.get("height") or 0)
            r_fps = st.get("avg_frame_rate") or st.get("r_frame_rate") or "30/1"
            if "/" in r_fps:
                num, den = r_fps.split("/", 1)
                if float(den) > 0:
                    fps = round(float(num) / float(den), 3)
            if duration <= 0 and st.get("duration"):
                duration = float(st["duration"])
        elif codec_type == "audio":
            has_audio = True
            if duration <= 0 and st.get("duration"):
                duration = float(st["duration"])

    return {
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": fps,
        "has_video": has_video,
        "has_audio": has_audio,
    }


def extract_waveform_peaks(file_path: str | Path, num_bars: int = 160) -> list[float]:
    """Extract normalized RMS amplitude bars (0.0 - 1.0) for timeline waveform display."""
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(file_path),
        "-ac",
        "1",
        "-ar",
        "4000",
        "-f",
        "s16le",
        "-",
    ]
    res = _run_cmd(cmd)
    if res.returncode != 0 or not res.stdout:
        return [0.15] * num_bars

    sample_count = len(res.stdout) // 2
    if sample_count < num_bars:
        return [0.15] * num_bars

    samples = np.frombuffer(res.stdout[: sample_count * 2], dtype=np.int16).astype(np.float32)
    samples = np.abs(samples) / 32768.0
    chunks = np.array_split(samples, num_bars)
    peaks = [float(np.percentile(chunk, 92)) if len(chunk) else 0.0 for chunk in chunks]
    max_peak = max(peaks) if peaks else 1.0
    if max_peak <= 1e-5:
        return [0.05] * num_bars
    return [round(min(1.0, p / max_peak), 3) for p in peaks]


def generate_thumbnail(file_path: str | Path, output_path: str | Path, timestamp: float = 0.5) -> bool:
    """Create a JPEG thumbnail for a video file."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{max(0.0, timestamp):.2f}",
        "-i",
        str(file_path),
        "-vframes",
        "1",
        "-vf",
        "scale=320:-1",
        str(out),
    ]
    res = _run_cmd(cmd)
    if res.returncode != 0 and timestamp > 0:
        # Retry at t=0 for ultra-short clips
        cmd[5] = "0.00"
        res = _run_cmd(cmd)
    return res.returncode == 0 and out.exists()

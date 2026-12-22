"""Silence detection and speech segment builder for UGC/SBV A-roll."""

from pathlib import Path
import re
import subprocess
from .media_probe import probe_media

_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.+-eE]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.+-eE]+)")


def detect_speech_segments(
    media_path: str | Path,
    threshold_db: float = -32.0,
    min_silence_duration: float = 0.35,
    padding: float = 0.09,
    voice_band_filter: bool = True,
) -> dict:
    """Analyze audio with FFmpeg silencedetect and compute kept speech segments.

    Returns dict with:
      - source_duration: float
      - edited_duration: float
      - removed_duration: float
      - silences: list[{start, end, duration}]
      - segments: list[{id, source_start, source_end, timeline_start, timeline_end, duration, enabled}]
    """
    info = probe_media(media_path)
    duration = info["duration"]
    if duration <= 0:
        return {
            "source_duration": 0.0,
            "edited_duration": 0.0,
            "removed_duration": 0.0,
            "silences": [],
            "segments": [],
        }

    if not info["has_audio"]:
        seg = {
            "id": "seg-1",
            "source_start": 0.0,
            "source_end": round(duration, 3),
            "timeline_start": 0.0,
            "timeline_end": round(duration, 3),
            "duration": round(duration, 3),
            "enabled": True,
        }
        return {
            "source_duration": round(duration, 3),
            "edited_duration": round(duration, 3),
            "removed_duration": 0.0,
            "silences": [],
            "segments": [seg],
        }

    af_chain = []
    if voice_band_filter:
        af_chain.append("highpass=f=110,lowpass=f=4500")
    af_chain.append(f"silencedetect=noise={threshold_db}dB:d={max(0.1, min_silence_duration):.2f}")

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(media_path),
        "-af",
        ",".join(af_chain),
        "-vn",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    stderr_text = res.stderr.decode("utf-8", errors="replace")

    silences: list[dict] = []
    pending_start: float | None = None
    for line in stderr_text.splitlines():
        m_start = _SILENCE_START_RE.search(line)
        if m_start:
            pending_start = max(0.0, float(m_start.group(1)))
            continue
        m_end = _SILENCE_END_RE.search(line)
        if m_end and pending_start is not None:
            end_val = min(duration, float(m_end.group(1)))
            if end_val > pending_start:
                silences.append({
                    "start": round(pending_start, 3),
                    "end": round(end_val, 3),
                    "duration": round(end_val - pending_start, 3),
                })
            pending_start = None

    if pending_start is not None and duration > pending_start:
        silences.append({
            "start": round(pending_start, 3),
            "end": round(duration, 3),
            "duration": round(duration - pending_start, 3),
        })

    # Convert silence intervals into padded speech intervals
    speech_raw: list[tuple[float, float]] = []
    cursor = 0.0
    for s in silences:
        seg_start = max(0.0, cursor - padding) if cursor > 0 else max(0.0, cursor)
        seg_end = min(duration, s["start"] + padding)
        if seg_end - seg_start >= 0.14:
            speech_raw.append((seg_start, seg_end))
        cursor = s["end"]

    if cursor < duration:
        seg_start = max(0.0, cursor - padding) if cursor > 0 else 0.0
        seg_end = duration
        if seg_end - seg_start >= 0.14:
            speech_raw.append((seg_start, seg_end))

    # If the entire clip was flagged silent (e.g. very quiet recording), keep original
    if not speech_raw:
        speech_raw = [(0.0, duration)]

    # Merge overlapping or nearly touching speech intervals (< 0.08s gap)
    merged: list[list[float]] = []
    for start, end in speech_raw:
        if not merged:
            merged.append([start, end])
        elif start <= merged[-1][1] + 0.08:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    segments = []
    t_cursor = 0.0
    for idx, (s_start, s_end) in enumerate(merged, start=1):
        s_start_r = round(s_start, 3)
        s_end_r = round(s_end, 3)
        seg_dur = round(s_end_r - s_start_r, 3)
        if seg_dur <= 0.05:
            continue
        segments.append({
            "id": f"seg-{idx}",
            "source_start": s_start_r,
            "source_end": s_end_r,
            "timeline_start": round(t_cursor, 3),
            "timeline_end": round(t_cursor + seg_dur, 3),
            "duration": seg_dur,
            "enabled": True,
        })
        t_cursor += seg_dur

    edited_duration = round(t_cursor, 3)
    return {
        "source_duration": round(duration, 3),
        "edited_duration": edited_duration,
        "removed_duration": round(max(0.0, duration - edited_duration), 3),
        "silences": silences,
        "segments": segments,
    }


def recompute_timeline_positions(segments: list[dict]) -> tuple[list[dict], float]:
    """Recalculate timeline_start / timeline_end after user toggles segments on/off."""
    t_cursor = 0.0
    updated = []
    for seg in segments:
        seg_copy = dict(seg)
        dur = round(max(0.0, float(seg_copy["source_end"]) - float(seg_copy["source_start"])), 3)
        seg_copy["duration"] = dur
        if seg_copy.get("enabled", True):
            seg_copy["timeline_start"] = round(t_cursor, 3)
            seg_copy["timeline_end"] = round(t_cursor + dur, 3)
            t_cursor += dur
        else:
            seg_copy["timeline_start"] = None
            seg_copy["timeline_end"] = None
        updated.append(seg_copy)
    return updated, round(t_cursor, 3)


def map_source_time_to_timeline(source_time: float, segments: list[dict]) -> float | None:
    """Map an original A-roll timestamp to the cut timeline timestamp."""
    enabled = [s for s in segments if s.get("enabled", True)]
    for seg in enabled:
        if seg["source_start"] <= source_time <= seg["source_end"]:
            offset = source_time - seg["source_start"]
            return round(seg["timeline_start"] + offset, 3)
    # Snap to closest enabled segment boundary if inside a cut boundary padding
    best_dist = 9999.0
    best_time = None
    for seg in enabled:
        if abs(source_time - seg["source_start"]) < best_dist:
            best_dist = abs(source_time - seg["source_start"])
            best_time = seg["timeline_start"]
        if abs(source_time - seg["source_end"]) < best_dist:
            best_dist = abs(source_time - seg["source_end"])
            best_time = seg["timeline_end"]
    if best_dist <= 0.35:
        return round(best_time, 3) if best_time is not None else None
    return None

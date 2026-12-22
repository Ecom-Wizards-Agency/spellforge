"""Local Whisper transcription, script alignment fallback, and subtitle formatting."""

from pathlib import Path
import re
import subprocess
import tempfile
import wave
from typing import Any

import numpy as np

from .silence_cutter import map_source_time_to_timeline

_WHISPER_CACHE: dict[str, Any] = {}


def _load_wav_16k_float32(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _extract_wav_16k(media_path: str | Path, out_wav: Path) -> bool:
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(media_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return res.returncode == 0 and out_wav.exists()


def _get_whisper_model(model_size: str):
    if model_size in _WHISPER_CACHE:
        return _WHISPER_CACHE[model_size]
    from faster_whisper import WhisperModel

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    _WHISPER_CACHE[model_size] = model
    return model


def transcribe_with_whisper(
    media_path: str | Path,
    model_size: str = "base",
    language: str | None = None,
) -> dict:
    """Transcribe audio at word-level using faster-whisper."""
    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = Path(tmpdir) / "audio_16k.wav"
        if not _extract_wav_16k(media_path, wav_path):
            return {"engine": "error", "words": [], "text": "", "error": "Audio extraction failed"}

        try:
            model = _get_whisper_model(model_size)
            kwargs: dict[str, Any] = {
                "word_timestamps": True,
                "vad_filter": True,
                "vad_parameters": {"min_silence_duration_ms": 250},
            }
            if language:
                kwargs["language"] = language
            audio_input = _load_wav_16k_float32(wav_path)
            segments_iter, info = model.transcribe(audio_input, **kwargs)
            words = []
            text_parts = []
            for seg in segments_iter:
                text_parts.append(seg.text.strip())
                if seg.words:
                    for w in seg.words:
                        clean_w = w.word.strip()
                        if clean_w:
                            words.append({
                                "word": clean_w,
                                "start": round(float(w.start), 3),
                                "end": round(float(w.end), 3),
                            })
            return {
                "engine": f"faster-whisper ({model_size})",
                "language": getattr(info, "language", "en"),
                "words": words,
                "text": " ".join(text_parts).strip(),
            }
        except Exception as exc:
            return {"engine": "error", "words": [], "text": "", "error": str(exc)}


def align_script_to_segments(script_text: str, segments: list[dict]) -> list[dict]:
    """Fallback alignment: distribute spoken script words (excluding [DIRECTIVES]) across active speech segments."""
    clean_lines = [
        re.sub(r"\[[^\]]+\]", " ", ln).strip()
        for ln in script_text.splitlines()
        if ln.strip()
    ]
    clean_lines = [re.sub(r"\s+", " ", ln).strip() for ln in clean_lines if ln.strip()]
    tokens = []
    for ln in clean_lines:
        tokens.extend(ln.split())
    if not tokens:
        return []

    enabled = [s for s in segments if s.get("enabled", True)]
    if not enabled:
        return []

    total_dur = sum(s["duration"] for s in enabled)
    if total_dur <= 0:
        return []

    words = []
    cursor = 0
    for seg in enabled:
        share = max(1, round(len(tokens) * (seg["duration"] / total_dur)))
        seg_tokens = tokens[cursor : cursor + share]
        cursor += share
        if not seg_tokens:
            continue
        step = seg["duration"] / len(seg_tokens)
        for i, tok in enumerate(seg_tokens):
            w_start = seg["source_start"] + i * step
            w_end = min(seg["source_end"], w_start + step * 0.94)
            words.append({
                "word": tok,
                "start": round(w_start, 3),
                "end": round(max(w_start + 0.08, w_end), 3),
            })

    # Append any remaining tokens onto the last segment
    if cursor < len(tokens) and words:
        last_seg = enabled[-1]
        tail_tokens = tokens[cursor:]
        tail_dur = min(last_seg["duration"] * 0.4, len(tail_tokens) * 0.25)
        tail_start = max(last_seg["source_start"], last_seg["source_end"] - tail_dur)
        step = tail_dur / max(1, len(tail_tokens))
        for i, tok in enumerate(tail_tokens):
            w_start = tail_start + i * step
            words.append({
                "word": tok,
                "start": round(w_start, 3),
                "end": round(w_start + step * 0.9, 3),
            })

    return words


def map_words_and_build_captions(
    source_words: list[dict],
    segments: list[dict],
    max_words_per_cue: int = 3,
    max_chars_per_cue: int = 24,
) -> list[dict]:
    """Map source words onto the cut timeline and group into punchy e-com captions."""
    mapped_words = []
    for w in source_words:
        t_start = map_source_time_to_timeline(float(w["start"]), segments)
        t_end = map_source_time_to_timeline(float(w["end"]), segments)
        if t_start is None or t_end is None:
            continue
        if t_end <= t_start:
            t_end = round(t_start + 0.16, 3)
        mapped_words.append({
            "word": w["word"],
            "start": t_start,
            "end": t_end,
        })

    if not mapped_words:
        return []

    captions: list[dict] = []
    current_group: list[dict] = []
    char_count = 0

    def flush_group():
        nonlocal current_group, char_count
        if not current_group:
            return
        cue_id = f"cap-{len(captions) + 1}"
        captions.append({
            "id": cue_id,
            "start": current_group[0]["start"],
            "end": current_group[-1]["end"],
            "text": " ".join(item["word"] for item in current_group),
            "words": list(current_group),
        })
        current_group = []
        char_count = 0

    for idx, w in enumerate(mapped_words):
        gap = (w["start"] - current_group[-1]["end"]) if current_group else 0.0
        ends_sentence = current_group and current_group[-1]["word"][-1:] in ".!?"
        next_len = char_count + len(w["word"]) + (1 if current_group else 0)

        if current_group and (
            len(current_group) >= max_words_per_cue
            or next_len > max_chars_per_cue
            or gap > 0.35
            or ends_sentence
        ):
            flush_group()

        current_group.append(w)
        char_count += len(w["word"]) + (1 if len(current_group) > 1 else 0)

    flush_group()

    # Ensure strictly non-overlapping sequential timings
    for i in range(len(captions) - 1):
        if captions[i]["end"] > captions[i + 1]["start"]:
            captions[i]["end"] = round(max(captions[i]["start"] + 0.1, captions[i + 1]["start"] - 0.02), 3)

    return captions


def _format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _format_sbv_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs}:{mins:02d}:{secs:02d}.{ms:03d}"


def _format_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _hex_to_ass_bgr(hex_color: str, alpha_0_1: float = 1.0) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    # ASS alpha: 00 = opaque, FF = transparent
    a_val = int(round((1.0 - max(0.0, min(1.0, alpha_0_1))) * 255))
    return f"&H{a_val:02X}{b}{g}{r}"


def export_srt(captions: list[dict]) -> str:
    lines = []
    for idx, cap in enumerate(captions, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_srt_time(cap['start'])} --> {_format_srt_time(cap['end'])}")
        lines.append(cap["text"])
        lines.append("")
    return "\n".join(lines)


def export_sbv(captions: list[dict]) -> str:
    lines = []
    for cap in captions:
        lines.append(f"{_format_sbv_time(cap['start'])},{_format_sbv_time(cap['end'])}")
        lines.append(cap["text"])
        lines.append("")
    return "\n".join(lines)


def export_ass(
    captions: list[dict],
    style: dict,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
) -> str:
    """Generate styled ASS subtitle file with active-word highlight for FFmpeg burn-in."""
    font_name = style.get("font", "Arial Black")
    font_size = int(style.get("font_size", 70))
    bold = -1 if style.get("bold", True) else 0
    primary_bgr = _hex_to_ass_bgr(style.get("primary_color", "#FFFFFF"), 1.0)
    highlight_bgr = _hex_to_ass_bgr(style.get("highlight_color", "#FFE600"), 1.0)
    outline_bgr = _hex_to_ass_bgr(style.get("outline_color", "#000000"), 1.0)
    bg_opacity = float(style.get("bg_opacity", 0.0))
    back_bgr = _hex_to_ass_bgr(style.get("bg_color", "#000000"), bg_opacity if bg_opacity > 0 else 0.5)
    border_style = 3 if bg_opacity > 0.05 else 1
    outline_w = int(style.get("outline_width", 5))
    shadow = int(style.get("shadow", 3))
    margin_v = int(style.get("margin_v", 280))
    uppercase = bool(style.get("uppercase", True))
    highlight_active_word = bool(style.get("highlight_active_word", True))

    pos = style.get("position", "bottom_center")
    alignment = 2  # bottom-center
    if pos == "top_center":
        alignment = 8
    elif pos == "center":
        alignment = 5

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_bgr},{highlight_bgr},{outline_bgr},{back_bgr},{bold},0,0,0,100,100,0,0,{border_style},{outline_w},{shadow},{alignment},60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for cap in captions:
        words = cap.get("words") or []
        if not words or not highlight_active_word:
            txt = cap["text"].upper() if uppercase else cap["text"]
            txt = txt.replace("{", "(").replace("}", ")")
            events.append(
                f"Dialogue: 0,{_format_ass_time(cap['start'])},{_format_ass_time(cap['end'])},Default,,0,0,0,,{txt}"
            )
            continue

        # Emit per-word active highlight events so the currently spoken word glows in highlight_color
        for active_idx, active_w in enumerate(words):
            w_start = float(active_w["start"])
            w_end = float(words[active_idx + 1]["start"]) if active_idx + 1 < len(words) else float(cap["end"])
            if w_end <= w_start:
                w_end = w_start + 0.08
            parts = []
            for j, w in enumerate(words):
                token = (w["word"].upper() if uppercase else w["word"]).replace("{", "(").replace("}", ")")
                if j == active_idx:
                    parts.append(f"{{\\c{highlight_bgr}\\fscx108\\fscy108}}{token}{{\\c{primary_bgr}\\fscx100\\fscy100}}")
                else:
                    parts.append(token)
            line_text = " ".join(parts)
            events.append(
                f"Dialogue: 0,{_format_ass_time(w_start)},{_format_ass_time(w_end)},Default,,0,0,0,,{line_text}"
            )

    return header + "\n".join(events) + "\n"

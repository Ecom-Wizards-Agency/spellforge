"""Procedural e-commerce SFX and starter BGM generator (royalty-free, offline-ready)."""

from pathlib import Path
import wave
import numpy as np
from scipy.signal import butter, filtfilt

SAMPLE_RATE = 44100


def _write_wav_stereo(path: Path, left: np.ndarray, right: np.ndarray | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if right is None:
        right = left
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    scale = 0.88 / peak if peak > 0.88 else 1.0
    l_i16 = np.clip(left * scale * 32767.0, -32768, 32767).astype(np.int16)
    r_i16 = np.clip(right * scale * 32767.0, -32768, 32767).astype(np.int16)
    stereo = np.column_stack((l_i16, r_i16)).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(stereo.tobytes())


def _bandpass(sig: np.ndarray, low: float, high: float) -> np.ndarray:
    nyq = SAMPLE_RATE * 0.5
    b, a = butter(3, [max(20.0, low) / nyq, min(nyq - 50.0, high) / nyq], btype="band")
    return filtfilt(b, a, sig)


def _gen_whoosh(duration: float = 0.42, center_freq: float = 1100.0) -> tuple[np.ndarray, np.ndarray]:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n)
    # Time-varying envelope
    env = np.sin(np.pi * (t / duration)) ** 1.7
    low_band = _bandpass(noise, 180.0, center_freq)
    high_band = _bandpass(noise, center_freq * 0.8, min(7500.0, center_freq * 3.2))
    sweep = (1.0 - t / duration) * low_band + (t / duration) * high_band
    # Subtle stereo pan sweep
    pan = np.linspace(0.3, 0.7, n)
    sig = sweep * env * 0.9
    return sig * (1.0 - pan * 0.4), sig * (0.6 + pan * 0.4)


def _gen_pop(duration: float = 0.14) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    freq = 420.0 * np.exp(-t * 28.0) + 180.0
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    env = np.exp(-t * 32.0) * (1.0 - np.exp(-t * 450.0))
    return np.sin(phase) * env * 0.9


def _gen_ding(duration: float = 0.75) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    env = np.exp(-t * 5.8) * (1.0 - np.exp(-t * 300.0))
    sig = (
        0.65 * np.sin(2 * np.pi * 1318.5 * t)
        + 0.30 * np.sin(2 * np.pi * 2637.0 * t) * np.exp(-t * 8.0)
        + 0.15 * np.sin(2 * np.pi * 1975.5 * t)
    )
    return sig * env


def _gen_riser(duration: float = 1.2) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    rng = np.random.default_rng(7)
    noise = _bandpass(rng.standard_normal(n), 300.0, 4800.0)
    freq = 120.0 + 780.0 * (t / duration) ** 2.2
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    env = (t / duration) ** 2.0 * np.exp(-np.maximum(0.0, t - duration * 0.92) * 35.0)
    return (0.55 * np.sin(phase) + 0.45 * noise) * env


def _gen_bass_thump(duration: float = 0.38) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    freq = 135.0 * np.exp(-t * 18.0) + 42.0
    phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    env = np.exp(-t * 9.5) * (1.0 - np.exp(-t * 350.0))
    return np.tanh(1.6 * np.sin(phase)) * env


def _gen_shutter(duration: float = 0.18) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    rng = np.random.default_rng(99)
    click1 = _bandpass(rng.standard_normal(n), 1500.0, 7000.0) * np.exp(-t * 95.0)
    t2 = np.maximum(0.0, t - 0.055)
    mask2 = (t >= 0.055).astype(np.float32)
    click2 = _bandpass(rng.standard_normal(n), 1200.0, 6200.0) * np.exp(-t2 * 85.0) * mask2
    return (click1 + 0.85 * click2) * 0.9


def _gen_cash_chime(duration: float = 0.85) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    note1 = np.sin(2 * np.pi * 1567.98 * t) * np.exp(-t * 8.0)
    t2 = np.maximum(0.0, t - 0.11)
    mask2 = (t >= 0.11).astype(np.float32)
    note2 = np.sin(2 * np.pi * 2093.0 * t2) * np.exp(-t2 * 5.2) * mask2
    return (note1 + note2) * 0.6


def _gen_bgm_loop(style: str = "upbeat", duration: float = 16.0) -> tuple[np.ndarray, np.ndarray]:
    """Generate a clean 4-bar chord & pulse loop for UGC background music."""
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    # 120 BPM = 0.5s per beat, 2s per bar, 4 bars = 8s (x2 = 16s)
    beat_len = 0.5 if style == "upbeat" else 0.6667
    chords = (
        [(261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)]
        if style == "upbeat"
        else [(246.94, 293.66, 369.99), (220.00, 261.63, 329.63), (196.00, 246.94, 293.66), (164.81, 246.94, 329.63)]
    )
    bar_dur = duration / 4.0
    pad = np.zeros(n, dtype=np.float32)
    bass = np.zeros(n, dtype=np.float32)

    for idx, freqs in enumerate(chords):
        s_i = int(idx * bar_dur * SAMPLE_RATE)
        e_i = int((idx + 1) * bar_dur * SAMPLE_RATE)
        seg_t = t[s_i:e_i] - idx * bar_dur
        bar_env = np.minimum(1.0, seg_t / 0.08) * np.minimum(1.0, (bar_dur - seg_t) / 0.12)
        chord_sig = sum(np.sin(2 * np.pi * f * seg_t) for f in freqs) / 3.0
        pad[s_i:e_i] = chord_sig * bar_env * 0.28
        # Sub bass pulse on root
        root = freqs[0] * 0.5
        pulse = 0.5 + 0.5 * np.sin(2 * np.pi * (1.0 / beat_len) * seg_t - np.pi / 2)
        bass[s_i:e_i] = np.sin(2 * np.pi * root * seg_t) * (0.4 + 0.6 * pulse) * bar_env * 0.32

    # Soft rhythmic hat/kick pulse for upbeat
    perc = np.zeros(n, dtype=np.float32)
    if style == "upbeat":
        step = beat_len
        pos = 0.0
        while pos < duration - 0.05:
            idx0 = int(pos * SAMPLE_RATE)
            kick_n = min(int(0.12 * SAMPLE_RATE), n - idx0)
            kt = np.linspace(0, kick_n / SAMPLE_RATE, kick_n, endpoint=False)
            kf = 110.0 * np.exp(-kt * 25.0) + 48.0
            perc[idx0 : idx0 + kick_n] += np.sin(2 * np.pi * np.cumsum(kf) / SAMPLE_RATE) * np.exp(-kt * 16.0) * 0.35
            pos += step

    mix = pad + bass + perc
    # Gentle low-pass warmth
    mix = _bandpass(mix, 35.0, 3200.0)
    return mix, mix * 0.96


def ensure_starter_audio(sfx_dir: Path, bgm_dir: Path) -> None:
    """Create starter e-com SFX and BGM files if missing."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    bgm_dir.mkdir(parents=True, exist_ok=True)

    sfx_specs = {
        "whoosh_clean.wav": lambda: _gen_whoosh(0.42, 1100.0),
        "swoosh_fast.wav": lambda: _gen_whoosh(0.24, 1850.0),
        "pop_bubble.wav": lambda: (_gen_pop(0.14), None),
        "ding_bright.wav": lambda: (_gen_ding(0.75), None),
        "riser_tension.wav": lambda: (_gen_riser(1.2), None),
        "bass_thump.wav": lambda: (_gen_bass_thump(0.38), None),
        "shutter_snap.wav": lambda: (_gen_shutter(0.18), None),
        "cash_chime.wav": lambda: (_gen_cash_chime(0.85), None),
    }

    for fname, builder in sfx_specs.items():
        out = sfx_dir / fname
        if not out.exists():
            res = builder()
            if isinstance(res, tuple):
                _write_wav_stereo(out, res[0], res[1])
            else:
                _write_wav_stereo(out, res)

    bgm_specs = {
        "bgm_upbeat_ecom.wav": "upbeat",
        "bgm_chill_aesthetic.wav": "chill",
    }
    for fname, style in bgm_specs.items():
        out = bgm_dir / fname
        if not out.exists():
            l_ch, r_ch = _gen_bgm_loop(style=style, duration=16.0)
            _write_wav_stereo(out, l_ch, r_ch)

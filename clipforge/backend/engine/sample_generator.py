"""Generates a realistic sample UGC/SBV e-com project (A-roll with pauses + 3 B-roll clips) for instant testing."""

from pathlib import Path
import asyncio
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .media_probe import probe_media, extract_waveform_peaks, generate_thumbnail


DEMO_SCRIPT = """[HOOK] Stop scrolling if your skin still feels dry by noon!
[PROBLEM] Most moisturizers feel greasy on top and vanish in two hours.
[DEMO] Watch how GlowDrop Serum absorbs in seconds with zero stickiness.
[PROOF] Over twelve thousand five star reviews say their skin stays dewy all day.
[CTA] Tap the link below today and grab thirty percent off your first bottle."""


def _make_demo_clip_with_speech(out_video: Path, wav_path: Path) -> None:
    """Create a 1080x1920 vertical presenter clip with clear speech + deliberate 1.1s silent pauses."""
    # Synthesize speech via edge-tts or fallback to clear tonal voice-like cadence if offline
    spoken_parts = [
        "Stop scrolling if your skin still feels dry by noon.",
        "Most moisturizers feel greasy on top and vanish in two hours.",
        "Watch how GlowDrop Serum absorbs in seconds with zero stickiness.",
        "Over twelve thousand five star reviews say their skin stays dewy all day.",
        "Tap the link below today and grab thirty percent off your first bottle.",
    ]

    part_wavs: list[Path] = []
    work_dir = out_video.parent
    tts_ok = False
    try:
        import edge_tts

        async def _synth_all():
            for idx, txt in enumerate(spoken_parts):
                mp3_p = work_dir / f"_part_{idx}.mp3"
                comm = edge_tts.Communicate(txt, "en-US-AriaNeural", rate="+6%")
                await comm.save(str(mp3_p))
                part_wavs.append(mp3_p)

        asyncio.run(_synth_all())
        tts_ok = len(part_wavs) == len(spoken_parts)
    except Exception:
        tts_ok = False

    sr = 44100
    silence_gap = np.zeros(int(sr * 1.05), dtype=np.float32)
    chunks: list[np.ndarray] = [np.zeros(int(sr * 0.55), dtype=np.float32)]

    if tts_ok:
        for idx, p in enumerate(part_wavs):
            pcm_cmd = [
                "ffmpeg", "-y", "-v", "error", "-i", str(p),
                "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"
            ]
            res = subprocess.run(pcm_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            if res.returncode == 0 and res.stdout:
                arr = np.frombuffer(res.stdout, dtype=np.float32)
                chunks.append(arr)
                chunks.append(silence_gap)
            p.unlink(missing_ok=True)
    else:
        # Offline synthetic spoken cadence fallback (formant-like pulses)
        for dur in (2.2, 2.4, 2.5, 2.6, 2.3):
            n = int(sr * dur)
            t = np.linspace(0, dur, n, endpoint=False)
            f0 = 175.0 + 25.0 * np.sin(2 * np.pi * 1.8 * t)
            env = 0.55 + 0.45 * np.sin(2 * np.pi * 4.5 * t)
            sig = (
                0.5 * np.sin(2 * np.pi * f0 * t)
                + 0.3 * np.sin(4 * np.pi * f0 * t)
                + 0.2 * np.sin(6 * np.pi * f0 * t)
            ) * env * 0.4
            chunks.append(sig.astype(np.float32))
            chunks.append(silence_gap)

    full_audio = np.concatenate(chunks)
    total_dur = len(full_audio) / sr

    import wave
    i16 = np.clip(full_audio * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(i16.tobytes())

    # Render synthetic creator background frame with FFmpeg drawtext/color
    bg_img = work_dir / "_aroll_bg.png"
    img = Image.new("RGB", (720, 1280), (24, 30, 46))
    draw = ImageDraw.Draw(img)
    # Soft studio backdrop gradient & creator silhouette card
    for y in range(1280):
        c = int(22 + 28 * (y / 1280))
        draw.line([(0, y), (720, y)], fill=(c, c + 6, c + 24))
    draw.ellipse([240, 260, 480, 500], fill=(235, 195, 165))
    draw.rounded_rectangle([160, 520, 560, 1180], radius=90, fill=(56, 189, 248))
    draw.rounded_rectangle([140, 90, 580, 180], radius=24, fill=(15, 23, 42))
    draw.text((195, 122), "UGC CREATOR A-ROLL", fill=(248, 250, 252))
    img.save(bg_img)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-i", str(bg_img),
        "-i", str(wav_path),
        "-t", f"{total_dur:.2f}",
        "-vf", "fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest",
        str(out_video),
    ]
    subprocess.run(cmd, check=True)
    bg_img.unlink(missing_ok=True)


def _make_demo_broll(out_video: Path, title: str, bg_rgb: tuple[int, int, int], accent_rgb: tuple[int, int, int]) -> None:
    img_path = out_video.with_suffix(".png")
    img = Image.new("RGB", (720, 1280), bg_rgb)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([90, 280, 630, 960], radius=48, fill=accent_rgb)
    draw.rounded_rectangle([130, 340, 590, 820], radius=32, fill=(255, 255, 255))
    draw.text((155, 560), title, fill=(15, 23, 42))
    img.save(img_path)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-loop", "1", "-i", str(img_path),
        "-t", "3.2",
        "-vf", "zoompan=z='min(zoom+0.0018,1.18)':d=96:s=720x1280:fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "ultrafast", "-an",
        str(out_video),
    ]
    subprocess.run(cmd, check=True)
    img_path.unlink(missing_ok=True)


def populate_demo_project(project_dir: Path) -> dict:
    """Create demo A-roll and B-roll files inside project_dir/media and return metadata."""
    media_dir = project_dir / "media"
    broll_dir = media_dir / "broll"
    thumbs_dir = media_dir / "thumbs"
    media_dir.mkdir(parents=True, exist_ok=True)
    broll_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    aroll_path = media_dir / "demo_ugc_aroll.mp4"
    wav_path = media_dir / "demo_voice.wav"
    if not aroll_path.exists():
        _make_demo_clip_with_speech(aroll_path, wav_path)
    wav_path.unlink(missing_ok=True)

    broll_specs = [
        ("broll_dry_skin_problem.mp4", "PROBLEM: DRY SKIN", (45, 25, 38), (244, 63, 94), ["problem", "dry", "skin", "before"]),
        ("broll_serum_demo_texture.mp4", "DEMO: GLOWDROP SERUM", (16, 42, 54), (56, 189, 248), ["demo", "serum", "absorbs", "texture", "apply", "product"]),
        ("broll_5star_reviews_proof.mp4", "PROOF: 12,000+ REVIEWS", (36, 30, 18), (250, 204, 21), ["proof", "reviews", "stars", "dewy", "results", "cta"]),
    ]

    uploaded_broll = []
    for idx, (fname, title, bg, acc, tags) in enumerate(broll_specs, start=1):
        bp = broll_dir / fname
        if not bp.exists():
            _make_demo_broll(bp, title, bg, acc)
        info = probe_media(bp)
        thumb = thumbs_dir / f"{bp.stem}.jpg"
        generate_thumbnail(bp, thumb, 0.3)
        uploaded_broll.append({
            "id": f"demo-broll-{idx}",
            "category": "broll",
            "name": fname,
            "path": str(bp.resolve()),
            "thumb": str(thumb.resolve()) if thumb.exists() else "",
            "tags": tags,
            "duration": info["duration"],
            "width": info["width"],
            "height": info["height"],
        })

    aroll_info = probe_media(aroll_path)
    waveform = extract_waveform_peaks(aroll_path, 160)
    aroll_thumb = thumbs_dir / "aroll.jpg"
    generate_thumbnail(aroll_path, aroll_thumb, 0.4)

    return {
        "aroll_path": str(aroll_path.resolve()),
        "aroll_name": aroll_path.name,
        "aroll_info": aroll_info,
        "aroll_waveform": waveform,
        "aroll_thumb": str(aroll_thumb.resolve()) if aroll_thumb.exists() else "",
        "uploaded_broll": uploaded_broll,
        "script": DEMO_SCRIPT,
    }

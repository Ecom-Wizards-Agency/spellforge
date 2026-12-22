"""SpellForge CLI — Finished-Product UGC & SBV E-Com Video Editor + Studio Launcher."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# ClipForge backend: CLIPFORGE_BACKEND, else the copy bundled with this skill, else ~/Documents/ecom-ai-editor.
_BUNDLED_BACKEND = Path(__file__).resolve().parent.parent / "clipforge" / "backend"
BACKEND_DIR = Path(
    os.environ.get("CLIPFORGE_BACKEND")
    or (_BUNDLED_BACKEND if _BUNDLED_BACKEND.exists() else Path.home() / "Documents" / "ecom-ai-editor" / "backend")
)
if not BACKEND_DIR.exists():
    raise FileNotFoundError(
        f"ClipForge backend not found at {BACKEND_DIR}. "
        "Keep the clipforge/ folder next to scripts/ or set CLIPFORGE_BACKEND to its backend/ path."
    )
sys.path.insert(0, str(BACKEND_DIR))

from config import ASPECT_RATIOS, BGM_DIR, BRAND_TRANSITION_PROFILES, SFX_DIR, SUBTITLE_PRESETS, load_settings  # noqa: E402
from engine.asset_indexer import AUDIO_EXTS, IMAGE_EXTS, VIDEO_EXTS, scan_library  # noqa: E402
from engine.media_probe import probe_media  # noqa: E402
from engine.renderer import render_project  # noqa: E402
from engine.script_matcher import build_auto_edit_plan  # noqa: E402
from engine.sfx_synth import ensure_starter_audio  # noqa: E402
from engine.silence_cutter import detect_speech_segments  # noqa: E402
from engine.studio_memory import (  # noqa: E402
    VALID_CATEGORIES,
    learn_editing_lesson,
    learn_reference_style,
    recall_studio_memory,
    save_project_memory,
)
from engine.transcriber import (  # noqa: E402
    align_script_to_segments,
    export_ass,
    export_sbv,
    export_srt,
    map_words_and_build_captions,
    transcribe_with_whisper,
)
from engine.voice_unifier import is_seed_vc_available, replace_video_audio, unify_audio_clips  # noqa: E402


def _build_asset_entry(path: Path, category: str) -> dict:
    is_img = path.suffix.lower() in IMAGE_EXTS
    if is_img:
        info = {"duration": 4.0, "width": 1080, "height": 1920}
    else:
        info = probe_media(path)
    tags = [t.lower() for t in re.split(r"[^a-zA-Z0-9]+", path.stem) if len(t) >= 2]
    return {
        "id": f"cli-{category}-{abs(hash(str(path))) % 10**8}",
        "category": category,
        "media_type": "image" if is_img else ("video" if category == "broll" else "audio"),
        "name": path.name,
        "path": str(path.resolve()),
        "folder": str(path.parent),
        "tags": tags,
        "duration": info.get("duration", 0.0),
        "width": info.get("width", 0),
        "height": info.get("height", 0),
    }


_VO_NAME_RE = re.compile(
    r"(^|[\s_\-.])(vo|voice|voiceover|voice_over|narration|narrator|speech|dialogue|spoken|elevenlabs|tts)([\s_\-.]|$)",
    re.IGNORECASE,
)
_BGM_SFX_NAME_RE = re.compile(
    r"(^|[\s_\-.])(bgm|music|song|beat|instrumental|track|sfx|whoosh|riser|chime|pop|ding|thump|sound_effect)([\s_\-.]|$)",
    re.IGNORECASE,
)


def _expand_input_files(clip_paths: list[Path], exclude_path: Path | None = None) -> list[Path]:
    expanded: list[Path] = []
    seen: set[Path] = set()
    for raw in clip_paths:
        if not raw.exists():
            continue
        if raw.is_dir():
            for child in sorted(raw.rglob("*")):
                if child.is_file() and child.resolve() not in seen:
                    if exclude_path and child.resolve() == exclude_path:
                        continue
                    seen.add(child.resolve())
                    expanded.append(child.resolve())
        elif raw.resolve() not in seen:
            if exclude_path and raw.resolve() == exclude_path:
                continue
            seen.add(raw.resolve())
            expanded.append(raw.resolve())
    return expanded


def _classify_clips(
    clip_paths: list[Path], exclude_path: Path | None = None
) -> tuple[Path, list[Path], list[Path], list[Path], Path | None, Path | None]:
    """Auto-classify loose uploaded files or directories into (aroll, broll_list, sfx_list, music_list, auto_script, auto_vo)."""
    expanded = _expand_input_files(clip_paths, exclude_path=exclude_path)

    videos: list[tuple[Path, dict, float]] = []
    images: list[Path] = []
    sfx_list: list[Path] = []
    music_list: list[Path] = []
    vo_candidates: list[tuple[Path, float]] = []
    auto_script: Path | None = None

    for p in expanded:
        ext = p.suffix.lower()
        if ext in (".txt", ".md") and ("script" in p.stem.lower() or auto_script is None):
            if ext == ".txt" or "script" in p.stem.lower():
                auto_script = p
        elif ext in IMAGE_EXTS:
            images.append(p)
        elif ext in AUDIO_EXTS:
            info = probe_media(p)
            dur = float(info.get("duration", 0.0))
            if _VO_NAME_RE.search(p.stem) and not _BGM_SFX_NAME_RE.search(p.stem):
                vo_candidates.append((p, dur))
            elif dur <= 5.0:
                sfx_list.append(p)
            else:
                music_list.append(p)
        elif ext in VIDEO_EXTS:
            if p.stem.lower().startswith(("finished_", "final_", "out_", "_vo_base_")):
                continue
            info = probe_media(p)
            speech_score = 0.0
            if info.get("has_audio") and info.get("duration", 0) > 1.0:
                sil = detect_speech_segments(p)
                speech_score = sil.get("edited_duration", 0.0)
            nl = p.name.lower()
            if any(k in nl for k in ("aroll", "a-roll", "talking", "creator", "main", "hook")):
                speech_score += 20.0
            if any(k in nl for k in ("broll", "b-roll", "product", "demo", "closeup", "unbox")):
                speech_score -= 10.0
            videos.append((p, info, speech_score))

    if not videos:
        raise ValueError("No video clips found in inputs.")

    videos.sort(key=lambda x: (x[2], x[1].get("duration", 0.0)), reverse=True)
    aroll = videos[0][0]
    broll_list = [v[0] for v in videos[1:]] + images
    vo_candidates.sort(key=lambda x: x[1], reverse=True)
    auto_vo = vo_candidates[0][0] if vo_candidates else None
    return aroll, broll_list, sfx_list, music_list, auto_script, auto_vo


def _count_spoken_words(media_path: Path, model_size: str = "base") -> tuple[int, str, bool]:
    """Run fast Whisper check on up to first 30s of audio to distinguish real speech from BGM/ambient noise."""
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_wav = Path(tmpdir) / "voice_probe_30s.wav"
            res = subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-i", str(media_path),
                    "-t", "30",
                    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                    str(sample_wav),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            probe_target = sample_wav if (res.returncode == 0 and sample_wav.exists()) else media_path
            tr = transcribe_with_whisper(probe_target, model_size=model_size)
        if tr.get("engine") == "error":
            return 0, "", False
        words = tr.get("words") or []
        # Filter out trivial non-speech hallucinations (e.g. "[Music]", single punctuation)
        clean = [
            str(w.get("word", "")).strip()
            for w in words
            if re.search(r"[a-zA-Z0-9]{2,}", str(w.get("word", "")))
            and not re.match(r"^\[.*\]$", str(w.get("word", "")).strip())
        ]
        preview = " ".join(clean[:18])
        return len(clean), preview, True
    except Exception:
        return 0, "", False


def cmd_check_voice(args: argparse.Namespace) -> int:
    """Analyze clips & audio in a project folder to determine if spoken voiceover already exists or ElevenLabs VO is needed."""
    raw_paths: list[Path] = []
    if args.aroll:
        raw_paths.append(Path(args.aroll).resolve())
    for c in args.clips or []:
        raw_paths.append(Path(c).resolve())
    for d in args.dir or []:
        raw_paths.append(Path(d).resolve())
    if not raw_paths:
        print(json.dumps({"error": "Provide --dir, --clips, or --aroll."}), file=sys.stderr)
        return 1

    expanded = _expand_input_files(raw_paths)
    settings = load_settings()
    whisper_model = args.whisper_model or settings.get("whisper_model", "base")

    standalone_vo_files: list[dict] = []
    spoken_video_clips: list[dict] = []
    silent_or_broll_clips: list[dict] = []
    script_or_brief_files: list[str] = []
    total_video_dur = 0.0

    for p in expanded:
        ext = p.suffix.lower()
        if ext in (".txt", ".md", ".docx"):
            script_or_brief_files.append(str(p))
            continue

        if ext in AUDIO_EXTS:
            info = probe_media(p)
            dur = round(float(info.get("duration", 0.0)), 2)
            if _BGM_SFX_NAME_RE.search(p.stem) or dur <= 3.0:
                continue
            sil = detect_speech_segments(p)
            speech_sec = round(float(sil.get("edited_duration", 0.0)), 2)
            is_vo_named = bool(_VO_NAME_RE.search(p.stem))
            if speech_sec >= 0.8 or is_vo_named:
                word_cnt, preview, whisper_ok = _count_spoken_words(p, model_size=whisper_model)
                is_spoken = (word_cnt >= 3) if whisper_ok else (speech_sec >= 1.2)
                if is_spoken or (is_vo_named and speech_sec >= 0.8):
                    standalone_vo_files.append({
                        "path": str(p),
                        "duration": dur,
                        "speech_sec": speech_sec,
                        "words": word_cnt,
                        "whisper_verified": whisper_ok,
                        "transcript_preview": preview,
                    })
            continue

        if ext in VIDEO_EXTS:
            if p.stem.lower().startswith(("finished_", "final_", "out_", "_vo_base_")):
                continue
            info = probe_media(p)
            dur = round(float(info.get("duration", 0.0)), 2)
            total_video_dur += dur
            has_audio = bool(info.get("has_audio"))
            speech_sec = 0.0
            word_cnt = 0
            preview = ""
            whisper_ok = False
            if has_audio and dur >= 0.8:
                sil = detect_speech_segments(p)
                speech_sec = round(float(sil.get("edited_duration", 0.0)), 2)
                if speech_sec >= 0.8:
                    word_cnt, preview, whisper_ok = _count_spoken_words(p, model_size=whisper_model)
            is_spoken = (word_cnt >= 3) if whisper_ok else (speech_sec >= 1.2)
            entry = {
                "path": str(p),
                "duration": dur,
                "has_audio": has_audio,
                "speech_sec": speech_sec,
                "words": word_cnt,
                "whisper_verified": whisper_ok,
                "transcript_preview": preview,
            }
            if is_spoken:
                spoken_video_clips.append(entry)
            else:
                silent_or_broll_clips.append(entry)

    has_voice = bool(standalone_vo_files or spoken_video_clips)
    if spoken_video_clips:
        voice_source = "video_clip"
    elif standalone_vo_files:
        voice_source = "standalone_audio"
    else:
        voice_source = "none"

    is_silent_sbv = (args.mode == "sbv") and (not args.keep_audio)
    if is_silent_sbv:
        recommended_action = "silent_sbv_no_vo_needed"
    elif has_voice:
        recommended_action = "use_existing_voice"
    else:
        recommended_action = "generate_elevenlabs_vo"

    result = {
        "has_voice": has_voice,
        "voice_source": voice_source,
        "recommended_action": recommended_action,
        "standalone_vo_files": standalone_vo_files,
        "spoken_video_clips": spoken_video_clips,
        "silent_or_broll_clips": silent_or_broll_clips,
        "script_or_brief_files": script_or_brief_files,
        "total_video_duration_sec": round(total_video_dur, 2),
        "suggested_vo_words": max(15, int(round(total_video_dur * 2.4))) if total_video_dur > 0 else 45,
    }
    print(json.dumps(result, indent=2))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    target = Path(args.input).resolve()
    if not target.exists():
        print(json.dumps({"error": f"File not found: {target}"}), file=sys.stderr)
        return 1
    info = probe_media(target)
    info["path"] = str(target)
    print(json.dumps(info, indent=2))
    return 0


def cmd_studio(args: argparse.Namespace) -> int:
    from aiohttp import web
    from server import _pick_free_port, create_app

    port = _pick_free_port(args.port)
    print(f"SpellForge / ClipForge AI Web Studio running at http://127.0.0.1:{port}", flush=True)
    web.run_app(create_app(), host="127.0.0.1", port=port)
    return 0


def cmd_auto_edit(args: argparse.Namespace) -> int:
    ensure_starter_audio(SFX_DIR, BGM_DIR)
    settings = load_settings()

    extra_broll_entries: list[dict] = []
    extra_sfx_entries: list[dict] = []
    extra_music_entries: list[dict] = []

    out_mp4 = Path(args.output).resolve()
    auto_script_path: Path | None = None
    auto_vo_path: Path | None = None

    if args.aroll:
        aroll = Path(args.aroll).resolve()
        if not aroll.exists():
            print(f"Error: A-roll file not found: {aroll}", file=sys.stderr)
            return 1
    elif args.clips or args.dir:
        raw_paths = [Path(c).resolve() for c in (args.clips or [])] + [Path(d).resolve() for d in (args.dir or [])]
        aroll, b_files, s_files, m_files, auto_script_path, auto_vo_path = _classify_clips(raw_paths, exclude_path=out_mp4)
        extra_broll_entries.extend(_build_asset_entry(p, "broll") for p in b_files)
        extra_sfx_entries.extend(_build_asset_entry(p, "sfx") for p in s_files)
        extra_music_entries.extend(_build_asset_entry(p, "music") for p in m_files)
    else:
        print("Error: Provide --aroll, --clips, or --dir.", file=sys.stderr)
        return 1

    for bf in args.broll or []:
        bp = Path(bf).resolve()
        if bp.exists():
            extra_broll_entries.append(_build_asset_entry(bp, "broll"))

    script_text = args.script or ""
    if args.script_file:
        sp = Path(args.script_file).resolve()
        if not sp.exists():
            print(f"Error: Script file not found: {sp}", file=sys.stderr)
            return 1
        script_text = sp.read_text(encoding="utf-8")
    elif not script_text and auto_script_path and auto_script_path.exists():
        script_text = auto_script_path.read_text(encoding="utf-8")

    folders = {
        "broll": list(settings["library_folders"].get("broll", [])),
        "sfx": list(settings["library_folders"].get("sfx", [])),
        "music": list(settings["library_folders"].get("music", [])),
    }
    for d in args.broll_dir or []:
        folders["broll"].insert(0, str(Path(d).resolve()))
    for d in args.sfx_dir or []:
        folders["sfx"].insert(0, str(Path(d).resolve()))
    for d in args.music_dir or []:
        folders["music"].insert(0, str(Path(d).resolve()))

    with tempfile.TemporaryDirectory() as tmp_idx:
        library = scan_library(folders, Path(tmp_idx) / "index.json")

    is_organic = args.mode == "organic_ugc"
    is_explainer = args.mode == "explainer_ugc"
    is_sbv = args.mode == "sbv"
    is_cut_video = args.mode == "cut_video"
    mute_audio = (is_sbv and not args.keep_audio) or bool(args.mute_audio)

    # If user supplied (or folder auto-detected) a standalone voiceover track, mux it onto the base video first!
    effective_vo = args.voiceover or (str(auto_vo_path) if (auto_vo_path and not mute_audio) else "")
    if effective_vo:
        vo_path = Path(effective_vo).resolve()
        if not vo_path.exists():
            print(f"Error: Voiceover file not found: {vo_path}", file=sys.stderr)
            return 1
        vo_info = probe_media(vo_path)
        vo_dur = max(1.0, float(vo_info.get("duration") or 10.0))
        mux_path = out_mp4.parent / "_vo_base_aroll.mp4"
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-v", "error",
                "-stream_loop", "-1", "-i", str(aroll),
                "-i", str(vo_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-t", f"{vo_dur:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-c:a", "aac", "-b:a", "192k",
                str(mux_path),
            ],
            check=True,
        )
        aroll = mux_path

    min_sil = args.min_silence if args.min_silence is not None else (0.22 if is_explainer else (0.28 if (is_organic or is_cut_video) else 0.35))
    pad_sec = args.padding if args.padding is not None else (0.05 if is_explainer else (0.06 if (is_organic or is_cut_video) else 0.09))

    aroll_info = probe_media(aroll)
    if is_sbv and mute_audio:
        # Amazon SBV silent video: keep clean visual duration without chopping muted footage as "silence"
        dur_v = max(1.0, float(aroll_info.get("duration") or 5.0))
        sil_res = {
            "silences": [],
            "segments": [{"source_start": 0.0, "source_end": dur_v, "duration": dur_v, "timeline_start": 0.0, "timeline_end": dur_v, "enabled": True}],
            "edited_duration": dur_v,
        }
    else:
        sil_res = detect_speech_segments(
            aroll,
            threshold_db=args.threshold_db,
            min_silence_duration=min_sil,
            padding=pad_sec,
            voice_band_filter=not args.no_voice_band,
        )

    if is_sbv and mute_audio:
        words = align_script_to_segments(script_text, sil_res["segments"]) if script_text.strip() else []
        engine_label = "script-timed-silent-sbv" if words else "silent-sbv"
    else:
        tr = transcribe_with_whisper(aroll, model_size=args.whisper_model or settings.get("whisper_model", "base"))
        words = tr.get("words") or []
        engine_label = tr.get("engine", "unknown")
        if not words and script_text.strip():
            words = align_script_to_segments(script_text, sil_res["segments"])
            engine_label = "script-forced-alignment"

    default_aspect = "16:9" if (is_sbv or is_cut_video) else "9:16"
    aspect_key = args.aspect if (args.aspect and args.aspect in ASPECT_RATIOS) else default_aspect
    default_preset = (
        "minimal_brand" if is_sbv
        else ("explainer_clean" if is_explainer else ("organic_native" if is_organic else "hormozi_pop"))
    )
    preset_key = args.preset if (args.preset and args.preset in SUBTITLE_PRESETS) else default_preset
    sub_style = dict(SUBTITLE_PRESETS[preset_key])
    max_w = int(sub_style.get("max_words", 3))
    max_chars = 20 if preset_key == "organic_native" else 24
    captions = map_words_and_build_captions(words, sil_res["segments"], max_words_per_cue=max_w, max_chars_per_cue=max_chars)

    color_profile = args.color_profile or ("raw_log" if (is_organic and not args.no_raw_phone) else "none")
    if args.no_raw_phone:
        color_profile = "none"
    burn_subs = bool(args.burn_subs) if (is_explainer or is_sbv) else (not args.no_burn_subs)

    aroll_for_render = aroll
    if args.unify_voice:
        anchor = Path(args.unify_voice).resolve()
        if not anchor.exists():
            print(f"Error: Voice anchor file not found: {anchor}", file=sys.stderr)
            return 1
        if is_seed_vc_available():
            print(f"Unifying A-roll vocal cord, pitch & resonance against {anchor.name} via Seed-VC...", flush=True)
            vc_dir = out_mp4.parent / "_voice_unify"
            mapping = unify_audio_clips([aroll], anchor, vc_dir)
            uni_wav = Path(mapping[str(aroll.resolve())])
            aroll_for_render = replace_video_audio(aroll, uni_wav, vc_dir / f"{aroll.stem}_unified.mov")
        else:
            print("Warning: Seed-VC venv not installed; skipping neural voice unification.", file=sys.stderr)

    project = {
        "id": "cli_edit",
        "name": aroll.stem,
        "mode": args.mode,
        "aspect_ratio": aspect_key,
        "brand_style": args.brand_style or "auto",
        "default_broll_layout": args.broll_layout or "auto",
        "fps": 24 if is_sbv else 30,
        "mute_audio": mute_audio,
        "aroll_path": str(aroll_for_render),
        "aroll_name": aroll.name,
        "aroll_info": aroll_info,
        "script": script_text,
        "hud_variant": args.hud or "",
        "silences": sil_res["silences"],
        "segments": sil_res["segments"],
        "edited_duration": sil_res["edited_duration"],
        "source_words": words,
        "transcript_engine": engine_label,
        "captions": captions,
        "subtitle_preset": preset_key,
        "subtitle_style": sub_style,
        "burn_subtitles": burn_subs,
        "color_profile": color_profile,
        "raw_iphone_look": color_profile != "none",
        "raw_iphone_mic": is_organic and not args.no_raw_phone,
        "uploaded_broll": extra_broll_entries,
        "uploaded_sfx": extra_sfx_entries,
        "uploaded_music": extra_music_entries,
        "overlays_track": [],
    }

    plan = build_auto_edit_plan(project, library, settings)
    project.update(plan)

    if args.no_music and project.get("bgm"):
        project["bgm"]["enabled"] = False

    if args.plan_out:
        plan_path = Path(args.plan_out).resolve()
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(json.dumps(project, indent=2), encoding="utf-8")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    def _progress(pct: int, msg: str):
        print(f"[{pct:3d}%] {msg}", flush=True)

    render_res = render_project(project, out_mp4, progress_cb=_progress)

    if args.export_subs:
        fmt = args.export_subs.lower()
        ar = ASPECT_RATIOS[project["aspect_ratio"]]
        if fmt == "sbv":
            sub_txt = export_sbv(captions)
        elif fmt == "ass":
            sub_txt = export_ass(captions, sub_style, ar["width"], ar["height"])
        else:
            fmt = "srt"
            sub_txt = export_srt(captions)
        sub_out = out_mp4.with_suffix(f".{fmt}")
        sub_out.write_text(sub_txt, encoding="utf-8")
        print(f"Subtitles exported: {sub_out}")

    summary = {
        "aroll_selected": str(aroll),
        "output": render_res["output_path"],
        "duration": render_res["duration"],
        "mode": project["mode"],
        "brand_style": project.get("brand_style", ""),
        "subtitle_preset": preset_key,
        "segments_kept": len(project["segments"]),
        "silences_removed": len(project["silences"]),
        "captions": len(project["captions"]),
        "transcript_engine": engine_label,
        "broll_clips": len(project["broll_track"]),
        "zoom_cues": len(project.get("zoom_track", [])),
        "overlays": len(project.get("overlays_track", [])),
        "sfx_cues": len(project["sfx_track"]),
        "bgm": project.get("bgm", {}).get("name", "") if project.get("bgm", {}).get("enabled") else "",
    }
    print(json.dumps(summary, indent=2))
    return 0


def cmd_render_plan(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan).resolve()
    if not plan_path.exists():
        print(f"Error: Plan file not found: {plan_path}", file=sys.stderr)
        return 1
    project = json.loads(plan_path.read_text(encoding="utf-8"))
    out_mp4 = Path(args.output).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    res = render_project(project, out_mp4, progress_cb=lambda p, m: print(f"[{p:3d}%] {m}", flush=True))
    print(json.dumps(res, indent=2))
    return 0


def cmd_studio_audit(args: argparse.Namespace) -> int:
    """5-Chair Senior Studio QC Audit: Rec.709 color, A/V sync, black frames, LUFS/dBTP loudness, and QC contact sheet."""
    from PIL import Image, ImageDraw, ImageFont

    target = Path(args.input).resolve()
    if not target.exists():
        print(json.dumps({"error": f"File not found: {target}"}), file=sys.stderr)
        return 1

    # 1. ffprobe stream & sync telemetry
    ffp = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(target)],
        text=True,
    )
    meta = json.loads(ffp)
    v_stream = next((s for s in meta.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in meta.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt_dur = float(meta.get("format", {}).get("duration", 0.0) or 0.0)
    v_dur = float(v_stream.get("duration", fmt_dur) or fmt_dur)
    a_dur = float(a_stream.get("duration", fmt_dur) or fmt_dur)
    av_delta_ms = round(abs(v_dur - a_dur) * 1000.0, 1)

    width = int(v_stream.get("width", 0) or 0)
    height = int(v_stream.get("height", 0) or 0)
    color_space = v_stream.get("color_space", "unknown")
    fps_raw = str(v_stream.get("r_frame_rate", "0/1"))
    a_sr = int(a_stream.get("sample_rate", 0) or 0)
    a_kbps = int(int(a_stream.get("bit_rate", 0) or 0) // 1000)

    # 2. Loudness (ebur128) + blackdetect in one fast pass
    ebur_p = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(target),
            "-vf", "blackdetect=d=0.10:pix_th=0.10",
            "-af", "ebur128=peak=true",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    stderr = ebur_p.stderr or ""
    black_hits = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", stderr)
    black_frames = [
        {"start": float(s), "end": float(e), "duration": float(d)}
        for s, e, d in black_hits
    ]
    i_lufs = None
    tp_dbtp = None
    m_i = re.findall(r"\s+I:\s+([-\d.]+)\s+LUFS", stderr)
    if m_i:
        i_lufs = float(m_i[-1])
    m_tp = re.findall(r"\s+Peak:\s+([-\d.]+)\s+dBFS", stderr)
    if m_tp:
        tp_dbtp = float(m_tp[-1])

    # 3. Evaluate 5-Chair Senior Studio QC checks
    issues: list[str] = []
    warnings: list[str] = []
    mode = (args.mode or "").lower()
    if width == 0 or height == 0:
        issues.append("No video stream detected.")
    if av_delta_ms > 50.0:
        issues.append(f"A/V duration mismatch ({av_delta_ms} ms > 50 ms) — check sync.")
    if black_frames and any(b["start"] < 0.2 for b in black_frames):
        warnings.append("Opening black frame detected (Frame 1 should already be on subject/product in motion).")
    if color_space != "bt709":
        warnings.append(f"Video color_space is '{color_space}' (recommend Rec.709 bt709 tags).")

    if mode == "sbv" and not args.keep_audio:
        if a_kbps < 96:
            issues.append(f"Amazon SBV audio bitrate is {a_kbps} kbps (Amazon requires >= 96 kbps).")
        if i_lufs is not None and i_lufs > -50.0:
            warnings.append(f"Silent SBV mode audio is {i_lufs} LUFS (expected silent <= -50 LUFS).")
        if fps_raw not in ("24/1", "24000/1001"):
            warnings.append(f"SBV fps is {fps_raw} (cinema commercial standard is 24/1).")
    else:
        if tp_dbtp is not None and tp_dbtp > -0.8:
            issues.append(f"True peak {tp_dbtp} dBFS risks clipping on mobile speakers (target <= -1.0 dBTP).")
        if i_lufs is not None and (i_lufs < -22.0 or i_lufs > -10.5):
            warnings.append(f"Integrated loudness is {i_lufs} LUFS (target -16 to -13 LUFS for social/commercial).")

    # 4. Generate visual QC contact sheet (Frame 1, 25%, 50%, 75%, End) + 300px mobile strip for landscape/SBV
    sheet_path = Path(args.sheet_out).resolve() if args.sheet_out else (target.parent / f"{target.stem}_studio_qc.jpg")
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    dur_safe = max(0.5, fmt_dur)
    sample_ts = [
        min(0.12, dur_safe * 0.05),
        dur_safe * 0.25,
        dur_safe * 0.50,
        dur_safe * 0.75,
        max(0.1, dur_safe - 0.25),
    ]
    sample_labels = ["Frame 1 (Hook)", "25%", "50%", "75%", "End Frame"]
    frames: list[Image.Image] = []
    with tempfile.TemporaryDirectory() as td:
        for idx, ts in enumerate(sample_ts):
            fp = Path(td) / f"f_{idx}.png"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.3f}", "-i", str(target), "-frames:v", "1", str(fp)],
                check=False,
            )
            if fp.exists():
                frames.append(Image.open(fp).convert("RGB"))

    sheet_saved = ""
    if frames:
        is_land = width >= height
        tw = 360 if is_land else 260
        th = int(round(tw * (height / max(1, width))))
        gap = 12
        pad = 20
        n = len(frames)
        show_mobile = is_land or mode == "sbv"
        mob_h = 225 if show_mobile else 0
        sw = pad * 2 + n * tw + (n - 1) * gap
        sh = pad * 2 + 34 + th + 28 + (mob_h + 36 if show_mobile else 0)
        sheet = Image.new("RGB", (sw, sh), (20, 22, 26))
        draw = ImageDraw.Draw(sheet)
        try:
            f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 17)
            f_lbl = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 15)
        except Exception:
            f_hdr = ImageFont.load_default()
            f_lbl = f_hdr

        hdr_txt = (
            f"SPELLFORGE 5-CHAIR STUDIO QC  |  {width}x{height} @ {fps_raw} ({color_space})  |  "
            f"Loudness: {i_lufs if i_lufs is not None else 'N/A'} LUFS / Peak: {tp_dbtp if tp_dbtp is not None else 'N/A'} dBTP  |  "
            f"Audio: {a_sr}Hz {a_kbps}kbps  |  A/V Delta: {av_delta_ms}ms"
        )
        draw.text((pad, 14), hdr_txt, fill=(235, 232, 220), font=f_hdr)

        y_top = 48
        for i, im in enumerate(frames):
            x = pad + i * (tw + gap)
            sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y_top))
            draw.text((x + 4, y_top + th + 5), f"{sample_labels[i]} (t={sample_ts[i]:.2f}s)", fill=(215, 200, 155), font=f_lbl)

        if show_mobile:
            y_mob = y_top + th + 42
            draw.text((pad, y_mob), "300px AMAZON / MOBILE FEED LEGIBILITY CHECK (True 1:1 300x169px scale):", fill=(235, 232, 220), font=f_hdr)
            # Pick 3 key middle frames (25%, 50%, 75%) at exact 300x169 inside white cards
            pick_idxs = [0, 2, 3] if len(frames) >= 4 else list(range(len(frames)))
            for j, pi in enumerate(pick_idxs):
                cx = pad + j * 360
                cy = y_mob + 28
                draw.rounded_rectangle([cx, cy, cx + 332, cy + 206], radius=10, fill=(255, 255, 255))
                m_im = frames[pi].resize((300, int(round(300 * height / max(1, width)))), Image.Resampling.LANCZOS)
                sheet.paste(m_im, (cx + 16, cy + 12))
                draw.text((cx + 16, cy + 184), f"{sample_labels[pi]} · 300px mobile", fill=(86, 89, 89), font=f_lbl)

        sheet.save(sheet_path, quality=93)
        sheet_saved = str(sheet_path)

    report = {
        "input": str(target),
        "passed": len(issues) == 0,
        "video": {
            "resolution": f"{width}x{height}",
            "fps": fps_raw,
            "color_space": color_space,
            "duration_sec": round(fmt_dur, 2),
            "black_frames": black_frames,
        },
        "audio": {
            "sample_rate_hz": a_sr,
            "bitrate_kbps": a_kbps,
            "integrated_lufs": i_lufs,
            "true_peak_dbtp": tp_dbtp,
            "av_delta_ms": av_delta_ms,
        },
        "qc_sheet": sheet_saved,
        "issues": issues,
        "warnings": warnings,
    }
    print(json.dumps(report, indent=2))
    return 0


def cmd_learn_reference(args: argparse.Namespace) -> int:
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    entry = learn_reference_style(
        name=args.name,
        media_path=args.input or None,
        mode=args.mode or "",
        brand_style=args.brand_style or "",
        color_profile=args.color_profile or "",
        broll_layout=args.broll_layout or "",
        typography=args.typography or "",
        transitions=args.transitions or "",
        audio_notes=args.audio_notes or "",
        visual_notes=args.visual_notes or "",
        tags=tags,
    )
    print(json.dumps(entry, indent=2, ensure_ascii=False))
    return 0


def cmd_learn_lesson(args: argparse.Namespace) -> int:
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    res = learn_editing_lesson(
        category=args.category,
        title=args.title,
        rule=args.rule,
        source=args.source or "studio_experience",
        tags=tags,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def cmd_memory(args: argparse.Namespace) -> int:
    if args.mem_action == "recall":
        res = recall_studio_memory(
            project_query=args.project or "",
            style_query=args.style or "",
            topic_query=args.topic or "",
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.mem_action == "save-project":
        palette = [c.strip() for c in (args.palette or "").split(",") if c.strip()]
        comp = [c.strip() for c in (args.compliance or "").split(";") if c.strip()]
        res = save_project_memory(
            project_name=args.project,
            brand_style=args.brand_style or "",
            default_mode=args.mode or "",
            color_profile=args.color_profile or "",
            broll_layout=args.broll_layout or "",
            reference_style=args.reference_style or "",
            voice_id=args.voice_id or "",
            voice_anchor=args.voice_anchor or "",
            palette=palette or None,
            compliance_rules=comp or None,
            note=args.note or "",
            deliverable=args.deliverable or "",
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print("Unknown memory action", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="SpellForge UGC & SBV E-Com AI Video Editor CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Probe video/audio metadata")
    p_ins.add_argument("--input", required=True, help="Media file path")
    p_ins.set_defaults(func=cmd_inspect)

    p_aud = sub.add_parser("studio-audit", help="Run 5-Chair Senior Studio QC audit (Rec.709, LUFS/dBTP, black frames, A/V sync, QC contact sheet)")
    p_aud.add_argument("--input", required=True, help="Rendered MP4 file path")
    p_aud.add_argument("--mode", choices=["", "ugc", "sbv", "organic_ugc", "explainer_ugc", "cut_video"], default="", help="Target mode for compliance checks")
    p_aud.add_argument("--keep-audio", action="store_true", help="Set if SBV intentionally includes audio")
    p_aud.add_argument("--sheet-out", default="", help="Optional output path for QC contact sheet JPG")
    p_aud.set_defaults(func=cmd_studio_audit)

    p_cv = sub.add_parser("check-voice", help="Check whether project clips/audio already contain spoken voiceover or need ElevenLabs VO")
    p_cv.add_argument("--aroll", default="", help="Single video file path")
    p_cv.add_argument("--clips", nargs="+", help="Loose clip/audio files or folders")
    p_cv.add_argument("--dir", action="append", help="Project directory to scan")
    p_cv.add_argument("--mode", choices=["ugc", "sbv", "organic_ugc", "explainer_ugc", "cut_video"], default="organic_ugc", help="Target editing mode")
    p_cv.add_argument("--keep-audio", action="store_true", help="Keep voiceover even in sbv mode")
    p_cv.add_argument("--whisper-model", default="base", help="faster-whisper model for quick speech check (default: base)")
    p_cv.set_defaults(func=cmd_check_voice)

    p_st = sub.add_parser("studio", help="Launch ClipForge AI Web Studio")
    p_st.add_argument("--port", type=int, default=8910, help="Preferred HTTP port")
    p_st.set_defaults(func=cmd_studio)

    p_ae = sub.add_parser("auto-edit", help="Silence cut + captions + B-roll + SFX + BGM + render MP4")
    p_ae.add_argument("--aroll", default="", help="Talking-head A-roll video path")
    p_ae.add_argument("--clips", nargs="+", help="Loose clip files or folders (auto-classifies A-roll, B-roll, SFX, Music)")
    p_ae.add_argument("--dir", action="append", help="Folder containing A-roll, B-roll, SFX, Music, and optional script.txt")
    p_ae.add_argument("--broll", action="append", help="Individual B-roll clip path (repeatable)")
    p_ae.add_argument("--output", required=True, help="Output MP4 path")
    p_ae.add_argument("--script", default="", help="Inline script text")
    p_ae.add_argument("--script-file", default="", help="Path to script .txt file")
    p_ae.add_argument("--broll-dir", action="append", help="Folder of B-roll clips (repeatable)")
    p_ae.add_argument("--sfx-dir", action="append", help="Folder of SFX files (repeatable)")
    p_ae.add_argument("--music-dir", action="append", help="Folder of BGM files (repeatable)")
    p_ae.add_argument("--mode", choices=["ugc", "sbv", "organic_ugc", "explainer_ugc", "cut_video"], default="organic_ugc", help="Editing workflow mode (organic_ugc, explainer_ugc, ugc, sbv, cut_video)")
    p_ae.add_argument("--aspect", choices=["", *ASPECT_RATIOS.keys()], default="", help="Aspect ratio (auto: 9:16 for UGC/explainer, 16:9 for SBV & Cut Video)")
    p_ae.add_argument("--brand-style", choices=["auto", *BRAND_TRANSITION_PROFILES.keys()], default="auto", help="Product brand transition archetype (auto, luxury, clinical, organic, tech, bold)")
    p_ae.add_argument("--broll-layout", choices=["auto", "full", "split_top", "talking_head", "card_center"], default="auto", help="Default UGC B-roll layout (auto, full, split_top=top B-roll + bottom creator, talking_head, card_center)")
    p_ae.add_argument("--voiceover", default="", help="Optional standalone voiceover audio (.mp3/.wav) to sync with video clips & remove silence")
    p_ae.add_argument("--mute-audio", action="store_true", help="Output completely silent audio track (default in sbv Amazon mode)")
    p_ae.add_argument("--keep-audio", action="store_true", help="Keep voice/music/SFX even in sbv mode")
    p_ae.add_argument("--preset", choices=list(SUBTITLE_PRESETS.keys()), default="", help="Subtitle preset (defaults to organic_native for organic_ugc, explainer_clean for explainer_ugc, hormozi_pop otherwise)")
    p_ae.add_argument("--hud", choices=["", "rec", "glasses_rec"], default="", help="Optional top-right POV recording HUD badge")
    p_ae.add_argument("--whisper-model", default="", help="faster-whisper model (tiny, base, small)")
    p_ae.add_argument("--threshold-db", type=float, default=-32.0, help="Silence threshold in dB")
    p_ae.add_argument("--min-silence", type=float, default=None, help="Minimum silence duration (s)")
    p_ae.add_argument("--padding", type=float, default=None, help="Padding around speech (s)")
    p_ae.add_argument("--no-voice-band", action="store_true", help="Disable voice-band bandpass filter")
    p_ae.add_argument("--no-burn-subs", action="store_true", help="Do not burn subtitles into MP4")
    p_ae.add_argument("--burn-subs", action="store_true", help="Force burning subtitles into MP4 (e.g. opt-in for explainer_ugc)")
    p_ae.add_argument("--color-profile", choices=["", "raw_log", "iphone", "none"], default="", help="Organic color profile (defaults to raw_log in organic_ugc mode)")
    p_ae.add_argument("--unify-voice", default="", help="Optional clean anchor voice WAV/MP4 to unify pitch, timbre & resonance via Seed-VC")
    p_ae.add_argument("--no-raw-phone", action="store_true", help="Disable raw Log/iPhone camera & kitchen-mic de-AI pass in organic_ugc mode")
    p_ae.add_argument("--no-music", action="store_true", help="Disable background music")
    p_ae.add_argument("--export-subs", choices=["srt", "sbv", "ass"], default="", help="Export subtitle file")
    p_ae.add_argument("--plan-out", default="", help="Save editable timeline JSON plan")
    p_ae.set_defaults(func=cmd_auto_edit)

    p_rp = sub.add_parser("render-plan", help="Render an edited timeline plan JSON to MP4")
    p_rp.add_argument("--plan", required=True, help="Path to edit_plan.json")
    p_rp.add_argument("--output", required=True, help="Output MP4 path")
    p_rp.set_defaults(func=cmd_render_plan)

    p_lr = sub.add_parser("learn-reference", help="Analyze a reference video/image and save its reusable style DNA")
    p_lr.add_argument("--name", required=True, help="Human-readable style name (e.g. 'Blissta Corbel Luxury SBV')")
    p_lr.add_argument("--input", default="", help="Optional reference video/image file to extract technical/pacing/color/audio DNA")
    p_lr.add_argument("--mode", default="", help="Default SpellForge mode (organic_ugc, explainer_ugc, sbv, cut_video, ugc)")
    p_lr.add_argument("--brand-style", default="", help="Brand archetype (luxury, clinical, organic, tech, bold)")
    p_lr.add_argument("--color-profile", default="", help="Color grade profile (none, raw_log, iphone)")
    p_lr.add_argument("--broll-layout", default="", help="Default B-roll layout (auto, full, split_top, talking_head, card_center)")
    p_lr.add_argument("--typography", default="", help="Typography & headline notes")
    p_lr.add_argument("--transitions", default="", help="Transition & pacing notes")
    p_lr.add_argument("--audio-notes", default="", help="Voice, music, SFX & loudness notes")
    p_lr.add_argument("--visual-notes", default="", help="Framing, composition & visual craft notes")
    p_lr.add_argument("--tags", default="", help="Comma-separated search tags")
    p_lr.set_defaults(func=cmd_learn_reference)

    p_ll = sub.add_parser("learn-lesson", help="Save a new video/ad editing lesson into SpellForge's self-growing knowledge base")
    p_ll.add_argument("--category", choices=list(VALID_CATEGORIES), required=True, help="Craft category")
    p_ll.add_argument("--title", required=True, help="Short memorable rule title")
    p_ll.add_argument("--rule", required=True, help="Concrete, actionable video/ad editing lesson")
    p_ll.add_argument("--source", default="studio_experience", help="Where this lesson came from (user_feedback, studio_audit, web_research, reference_analysis)")
    p_ll.add_argument("--tags", default="", help="Comma-separated tags")
    p_ll.set_defaults(func=cmd_learn_lesson)

    p_mem = sub.add_parser("memory", help="Recall or update persistent project/brand memory & saved reference styles")
    mem_sub = p_mem.add_subparsers(dest="mem_action", required=True)

    p_mr = mem_sub.add_parser("recall", help="Recall project memory, saved reference styles, and relevant editing lessons")
    p_mr.add_argument("--project", default="", help="Project or brand name to recall")
    p_mr.add_argument("--style", default="", help="Saved reference style name to recall")
    p_mr.add_argument("--topic", default="", help="Optional topic keywords to filter editing lessons")
    p_mr.set_defaults(func=cmd_memory)

    p_ms = mem_sub.add_parser("save-project", help="Save or update persistent memory for a brand/project")
    p_ms.add_argument("--project", required=True, help="Brand or project name")
    p_ms.add_argument("--brand-style", default="", help="Brand archetype (luxury, clinical, organic, tech, bold)")
    p_ms.add_argument("--mode", default="", help="Preferred mode (organic_ugc, explainer_ugc, sbv, cut_video)")
    p_ms.add_argument("--color-profile", default="", help="Preferred color grade (none, raw_log, iphone)")
    p_ms.add_argument("--broll-layout", default="", help="Preferred UGC B-roll style (auto, full, split_top, talking_head, card_center)")
    p_ms.add_argument("--reference-style", default="", help="Default saved reference style slug")
    p_ms.add_argument("--voice-id", default="", help="Saved ElevenLabs voice_id")
    p_ms.add_argument("--voice-anchor", default="", help="Saved Seed-VC voice anchor path")
    p_ms.add_argument("--palette", default="", help="Comma-separated brand hex colors")
    p_ms.add_argument("--compliance", default="", help="Semicolon-separated brand/platform compliance rules")
    p_ms.add_argument("--note", default="", help="User preference, feedback, or revision lesson to remember")
    p_ms.add_argument("--deliverable", default="", help="Finished MP4 path to record in project ledger")
    p_ms.set_defaults(func=cmd_memory)

    return p


if __name__ == "__main__":
    parser = build_parser()
    ns = parser.parse_args()
    sys.exit(ns.func(ns))

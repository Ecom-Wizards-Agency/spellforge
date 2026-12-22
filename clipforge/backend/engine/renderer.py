"""FFmpeg video renderer: silence-cut concat, B-roll overlays, transitions, ASS subtitles, SFX & ducked BGM."""

from pathlib import Path
import re
import subprocess
import time
from typing import Callable

from PIL import Image

from config import ASPECT_RATIOS, BRAND_TRANSITION_PROFILES, SUBTITLE_PRESETS
from .overlay_renderer import materialize_overlays
from .talking_head_matting import (
    detect_creator_split_crop_y,
    detect_creator_zoom_anchor,
    extract_talking_head_cutout,
    is_talking_head_matting_available,
)
from .transcriber import export_ass


def _auto_resolve_sbv_themes(
    overlays: list[dict],
    aroll_path: Path | str,
    broll_items: list[dict],
    work_dir: Path | str,
) -> list[dict]:
    """Sample actual video luminance behind each sbv_card with theme='auto' to pick crisp dark vs light text."""
    resolved = []
    aroll_path = Path(aroll_path)
    probe_dir = Path(work_dir) / "_sbv_luma"
    for idx, ov in enumerate(overlays):
        o = dict(ov)
        if str(o.get("type", "")).lower() == "sbv_card" and str(o.get("theme", "auto")).lower() == "auto":
            t_mid = (float(o.get("start", 0.0)) + float(o.get("end", 2.0))) / 2.0
            # Check if a full-screen B-roll covers t_mid
            src_video = aroll_path
            src_t = t_mid
            for b in broll_items:
                if b.get("layout", "full") == "full" and float(b["start"]) <= t_mid <= float(b["end"]):
                    src_video = Path(b["path"])
                    src_t = max(0.0, float(b.get("clip_offset", 0.0)) + (t_mid - float(b["start"])))
                    break
            try:
                probe_dir.mkdir(parents=True, exist_ok=True)
                jpg = probe_dir / f"luma_{idx}.jpg"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", f"{src_t:.3f}", "-i", str(src_video), "-frames:v", "1", "-q:v", "5", str(jpg)],
                    check=True,
                )
                im = Image.open(jpg).convert("L")
                iw, ih = im.size
                pos = str(o.get("position", "left")).lower()
                if pos == "right":
                    box = (int(iw * 0.56), int(ih * 0.25), int(iw * 0.92), int(ih * 0.75))
                elif pos == "upper_right":
                    box = (int(iw * 0.54), int(ih * 0.12), int(iw * 0.92), int(ih * 0.50))
                elif pos == "upper_left":
                    box = (int(iw * 0.08), int(ih * 0.12), int(iw * 0.46), int(ih * 0.50))
                elif pos == "lower_left":
                    box = (int(iw * 0.08), int(ih * 0.55), int(iw * 0.46), int(ih * 0.90))
                elif pos == "center":
                    box = (int(iw * 0.20), int(ih * 0.30), int(iw * 0.80), int(ih * 0.70))
                else:
                    box = (int(iw * 0.08), int(ih * 0.25), int(iw * 0.46), int(ih * 0.75))
                crop = im.crop(box)
                pixels = list(crop.getdata())
                mean_luma = sum(pixels) / max(1, len(pixels))
                o["theme"] = "light" if mean_luma > 138 else "dark"
                o["_sampled_luma"] = round(mean_luma, 1)
            except Exception:
                o["theme"] = "dark"
        resolved.append(o)
    return resolved


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a Windows path for FFmpeg's ass= / subtitles= filter."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def _scale_crop_filter(width: int, height: int, fps: int = 30) -> str:
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p"
    )


def _raw_iphone_video_filter(width: int, height: int, color_profile: str = "raw_log") -> str:
    """De-AI glossy footage into realistic unpolished raw/Log or iPhone indoor UGC.

    color_profile:
      - 'raw_log' (default for organic_ugc): flat ungraded Apple Log / S-Log raw camera look
        (lifted shadow floor, rolled highlights, muted natural desaturated color, subtle CMOS grain)
      - 'iphone': subtler unpolished iPhone front-camera indoor look
    """
    sw = int(round(width * 1.022))
    sh = int(round(height * 1.022))
    sw += sw % 2
    sh += sh % 2
    mx = max(2, (sw - width) // 2)
    my = max(2, (sh - height) // 2)
    dx1, dx2 = max(1, int(mx * 0.45)), max(1, int(mx * 0.20))
    dy1, dy2 = max(1, int(my * 0.25)), max(1, int(my * 0.12))
    handheld = (
        f"scale={sw}:{sh},crop={width}:{height}:"
        f"x='{mx}+{dx1}*sin(t*1.05)+{dx2}*cos(t*2.15)':"
        f"y='{my}+{dy1}*cos(t*0.85)+{dy2}*sin(t*1.75)',"
    )
    if color_profile == "iphone":
        return (
            handheld
            + "eq=saturation=0.85:contrast=0.96:brightness=0.008:gamma=1.02,"
            "colorbalance=rs=-0.028:gs=0.004:bs=0.028:rm=-0.022:gm=0.004:bm=0.022:rh=0.008:gh=0.004:bh=-0.008,"
            "curves=all='0/0.022 0.25/0.258 0.5/0.505 0.85/0.86 1/0.982',"
            "unsharp=3:3:-0.22:3:3:0.0,"
            "noise=alls=6:allf=t+u"
        )
    # Default: true flat raw Log footage profile (Apple Log / S-Log ungraded camera-original)
    return (
        handheld
        + "eq=saturation=0.78:contrast=0.92:brightness=0.006:gamma=1.03,"
        "colorbalance=rs=-0.022:gs=0.004:bs=0.022:rm=-0.016:gm=0.003:bm=0.014:rh=-0.004:gh=0.002:bh=0.004,"
        "curves=all='0/0.048 0.20/0.228 0.50/0.508 0.84/0.815 1/0.942',"
        "unsharp=3:3:-0.24:3:3:0.0,"
        "noise=alls=4:allf=t+u"
    )


def _raw_iphone_mic_filter() -> str:
    """Transparent natural human voice finishing (full-band warmth & air; no metallic comb-filtering or phone bandpass)."""
    return (
        "highpass=f=70:poles=2,"
        "equalizer=f=280:t=q:w=1.4:g=-1.2,"
        "highshelf=f=9500:g=-1.2,"
        "acompressor=threshold=-20dB:ratio=1.7:attack=25:release=220:makeup=2.2dB,"
        "loudnorm=I=-15:TP=-1.5:LRA=8,"
        "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    )


def _studio_broadcast_voice_filter() -> str:
    """Senior sound designer broadcast vocal chain: rumble HPF, boxiness trim, presence lift, optical leveling, -15 LUFS."""
    return (
        "highpass=f=75:poles=2,"
        "equalizer=f=280:t=q:w=1.4:g=-1.5,"
        "equalizer=f=3200:t=q:w=1.2:g=1.4,"
        "highshelf=f=9500:g=-1.0,"
        "acompressor=threshold=-20dB:ratio=2.0:attack=20:release=200:makeup=1.5dB,"
        "loudnorm=I=-15:TP=-1.5:LRA=8,"
        "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    )


def render_project(
    project: dict,
    output_path: Path,
    progress_cb: Callable[[int, str], None] | None = None,
) -> dict:
    """Render the full edited UGC/SBV video to MP4 via FFmpeg."""
    def report(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    ar_key = project.get("aspect_ratio", "9:16")
    ar = ASPECT_RATIOS.get(ar_key, ASPECT_RATIOS["9:16"])
    width, height = ar["width"], ar["height"]
    mode = project.get("mode", "ugc")
    is_sbv = mode == "sbv"
    fps = int(project.get("fps") or (24 if is_sbv else 30))
    audio_sr = 48000 if is_sbv else 44100

    aroll_path = Path(project["aroll_path"])
    if not aroll_path.exists():
        raise FileNotFoundError(f"A-roll video not found: {aroll_path}")

    segments = [s for s in project.get("segments", []) if s.get("enabled", True)]
    if not segments:
        raise ValueError("No enabled speech segments to render.")

    work_dir = output_path.parent
    work_dir.mkdir(parents=True, exist_ok=True)

    report(8, "Preparing A-roll cuts and subtitles...")

    # Build ASS subtitle file
    is_organic = mode == "organic_ugc"
    is_explainer = mode == "explainer_ugc"
    is_cut_video = mode == "cut_video"
    mute_audio = bool(project.get("mute_audio", is_sbv))
    default_preset = (
        "minimal_brand" if is_sbv
        else ("explainer_clean" if is_explainer else ("organic_native" if is_organic else "hormozi_pop"))
    )
    preset_id = project.get("subtitle_preset", default_preset)
    sub_style = dict(SUBTITLE_PRESETS.get(preset_id, SUBTITLE_PRESETS[default_preset]))
    if project.get("subtitle_style"):
        sub_style.update(project["subtitle_style"])
    # Landscape 16:9 safe margin clamp so vertical 9:16 margins (e.g. 560px) never push captions onto the face!
    if width > height:
        sub_style["margin_v"] = min(int(sub_style.get("margin_v", 120)), int(height * 0.12))
    elif str(project.get("default_broll_layout", "")).lower() in ("split_top", "split_screen", "split"):
        # Vertical 9:16 Split-Screen UGC: place captions cleanly on the 50/50 split seam so they never cover top product or bottom creator's face!
        sub_style["margin_v"] = int(round(height * 0.482))

    captions = project.get("captions", [])
    ass_path = work_dir / "captions.ass"
    ass_content = export_ass(captions, sub_style, play_res_x=width, play_res_y=height)
    ass_path.write_text(ass_content, encoding="utf-8")

    # Collect valid B-roll, SFX, and BGM inputs
    broll_items = [b for b in project.get("broll_track", []) if Path(b["path"]).exists()]
    sfx_items = [s for s in project.get("sfx_track", []) if Path(s["path"]).exists()]
    bgm = project.get("bgm") or {}
    bgm_path = Path(bgm["path"]) if bgm.get("enabled") and bgm.get("path") and Path(bgm["path"]).exists() else None

    # Pre-matte scene-based background-removed talking-head cutouts ONLY for beats with layout=='talking_head'
    th_cutouts: dict[int, dict] = {}
    th_dir = work_dir / "_talking_head"
    for b_idx, b in enumerate(broll_items):
        if str(b.get("layout", "")).lower() == "talking_head":
            if is_talking_head_matting_available():
                report(12, f"Matting talking-head cutout for scene {b_idx + 1}...")
                th_mov = th_dir / f"th_cutout_{b_idx:02d}.mov"
                th_meta = extract_talking_head_cutout(
                    aroll_path=aroll_path,
                    segments=segments,
                    b_start=float(b["start"]),
                    b_end=float(b["end"]),
                    out_mov_path=th_mov,
                    canvas_w=width,
                    canvas_h=height,
                    fps=fps,
                    scale_ratio=float(b.get("talking_head_scale", 0.44)),
                    source_override=str(b.get("talking_head_source", "") or ""),
                )
                th_meta["pos"] = str(b.get("talking_head_pos", "bottom_right")).lower()
                th_cutouts[b_idx] = th_meta

    # Auto-resolve dark vs light SBV card themes from actual background luminance for guaranteed legibility
    raw_overlays = _auto_resolve_sbv_themes(project.get("overlays_track", []), aroll_path, broll_items, work_dir)
    # Materialize native sticker / HUD / SBV card overlays into RGBA PNGs
    overlay_pngs = materialize_overlays(raw_overlays, work_dir, width, height)

    # Check if A-roll actually has audio stream (forced silent in mute_audio / Amazon SBV mode)
    has_aroll_audio = (not mute_audio) and bool(project.get("aroll_info", {}).get("has_audio", True))
    if mute_audio:
        sfx_items = []
        bgm_path = None

    cmd = ["ffmpeg", "-y", "-hide_banner"]
    # Input 0: A-roll
    cmd.extend(["-i", str(aroll_path)])
    input_idx = 1

    img_exts = {".jpg", ".jpeg", ".png", ".webp"}
    broll_input_map: list[tuple[int, dict]] = []
    for b in broll_items:
        bp = Path(b["path"])
        if bp.suffix.lower() in img_exts:
            cmd.extend(["-loop", "1", "-i", str(bp)])
        else:
            cmd.extend(["-stream_loop", "-1", "-i", str(bp)])
        broll_input_map.append((input_idx, b))
        input_idx += 1

    th_input_map: dict[int, tuple[int, dict]] = {}
    for b_idx, th_meta in th_cutouts.items():
        cmd.extend(["-i", str(th_meta["path"])])
        th_input_map[b_idx] = (input_idx, th_meta)
        input_idx += 1

    overlay_input_map: list[tuple[int, dict]] = []
    for ov in overlay_pngs:
        cmd.extend(["-i", str(ov["path"])])
        overlay_input_map.append((input_idx, ov))
        input_idx += 1

    sfx_input_map: list[tuple[int, dict]] = []
    for s in sfx_items:
        cmd.extend(["-i", str(s["path"])])
        sfx_input_map.append((input_idx, s))
        input_idx += 1

    bgm_input_idx: int | None = None
    if bgm_path:
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        bgm_input_idx = input_idx
        input_idx += 1

    filters: list[str] = []
    sc_base = _scale_crop_filter(width, height, fps)

    # 1. Cut & concat A-roll segments (frame-locked to exact 30fps frames & interleaved v=1:a=1 to prevent drift!)
    seg_pairs: list[str] = []
    v_seg_labels: list[str] = []
    total_dur = 0.0
    for idx, seg in enumerate(segments):
        s_start = float(seg["source_start"])
        s_end = float(seg["source_end"])
        raw_dur = max(1.0 / fps, s_end - s_start)
        n_frames = max(1, int(round(raw_dur * fps)))
        exact_dur = n_frames / float(fps)
        total_dur += exact_dur

        v_lbl = f"[vs{idx}]"
        # Phrase-driven zoom_track now handles UGC emphasis zooms; keep subtle 1.04x fallback only for cut_video without zoom_track
        zoom_fx = (
            ",scale=iw*1.04:ih*1.04:flags=lanczos,crop=iw/1.04:ih/1.04"
            if (mode == "cut_video" and not project.get("zoom_track") and idx % 2 == 1 and len(segments) > 1 and exact_dur >= 1.8)
            else ""
        )
        filters.append(
            f"[0:v]trim=start={s_start:.6f},setpts=PTS-STARTPTS,{sc_base}{zoom_fx},trim=end_frame={n_frames},setpts=PTS-STARTPTS{v_lbl}"
        )
        v_seg_labels.append(v_lbl)
        if has_aroll_audio:
            a_lbl = f"[as{idx}]"
            # 12ms sine micro-fades on every cut boundary eliminate waveform clicks/pops while preserving crisp consonants
            mf = min(0.012, exact_dur * 0.20)
            mf_out = max(0.0, exact_dur - mf)
            filters.append(
                f"[0:a]atrim=start={s_start:.6f}:duration={exact_dur:.6f},asetpts=PTS-STARTPTS,"
                f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"apad=whole_dur={exact_dur:.6f},atrim=0:{exact_dur:.6f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={mf:.4f}:curve=qsin,afade=t=out:st={mf_out:.6f}:d={mf:.4f}:curve=qsin{a_lbl}"
            )
            seg_pairs.append(f"{v_lbl}{a_lbl}")

    brand_key = str(project.get("brand_style") or ("luxury" if is_sbv else "bold")).lower()
    brand_prof = BRAND_TRANSITION_PROFILES.get(brand_key, BRAND_TRANSITION_PROFILES["luxury"])
    brand_tr_dur = float(brand_prof["transition_duration"])
    brand_xfade = str(brand_prof["xfade_name"])
    color_profile = project.get("color_profile", "raw_log" if is_organic else "none")
    raw_phone_look = bool(project.get("raw_iphone_look", is_organic)) and color_profile != "none"
    raw_phone_mic = bool(project.get("raw_iphone_mic", is_organic))

    if has_aroll_audio:
        if len(seg_pairs) > 1:
            filters.append(f"{''.join(seg_pairs)}concat=n={len(seg_pairs)}:v=1:a=1[v_aroll][a_voice_raw]")
        else:
            filters.append(f"{v_seg_labels[0]}null[v_aroll]")
            filters.append("[as0]anull[a_voice_raw]")
        if raw_phone_mic:
            filters.append(f"[a_voice_raw]{_raw_iphone_mic_filter()},apad=whole_dur={total_dur:.6f},atrim=0:{total_dur:.6f}[a_voice_mic]")
            filters.append(
                f"anoisesrc=color=pink:r=44100:d={max(0.5, total_dur):.6f},"
                "aformat=sample_fmts=fltp:channel_layouts=stereo,highpass=f=60,lowpass=f=5500,volume=0.0014[a_roomtone]"
            )
            filters.append("[a_voice_mic][a_roomtone]amix=inputs=2:duration=first:normalize=0[a_voice]")
        else:
            filters.append(
                f"[a_voice_raw]{_studio_broadcast_voice_filter()},"
                f"apad=whole_dur={total_dur:.6f},atrim=0:{total_dur:.6f}[a_voice_pro]"
            )
            filters.append(
                f"anoisesrc=color=pink:r=44100:d={max(0.5, total_dur):.6f},"
                "aformat=sample_fmts=fltp:channel_layouts=stereo,highpass=f=60,lowpass=f=5000,volume=0.0008[a_roomglue]"
            )
            filters.append("[a_voice_pro][a_roomglue]amix=inputs=2:duration=first:normalize=0[a_voice]")
    else:
        if len(v_seg_labels) > 1 and is_sbv:
            # Brand-driven smooth xfade between sequential silent Amazon SBV scenes!
            xf_d = min(brand_tr_dur, 0.45)
            cur_xf = v_seg_labels[0]
            acc_dur = (int(round(max(1.0 / fps, float(segments[0]["source_end"]) - float(segments[0]["source_start"])) * fps))) / float(fps)
            for s_i in range(1, len(v_seg_labels)):
                seg_d = (int(round(max(1.0 / fps, float(segments[s_i]["source_end"]) - float(segments[s_i]["source_start"])) * fps))) / float(fps)
                eff_d = min(xf_d, max(0.12, min(acc_dur, seg_d) * 0.35))
                off = max(0.0, acc_dur - eff_d)
                nxt_xf = "[v_aroll]" if s_i == len(v_seg_labels) - 1 else f"[vxf{s_i}]"
                filters.append(f"{cur_xf}{v_seg_labels[s_i]}xfade=transition={brand_xfade}:duration={eff_d:.3f}:offset={off:.3f}{nxt_xf}")
                cur_xf = nxt_xf
                acc_dur = off + seg_d
            total_dur = acc_dur
        elif len(v_seg_labels) > 1:
            filters.append(f"{''.join(v_seg_labels)}concat=n={len(v_seg_labels)}:v=1:a=0[v_aroll]")
        else:
            filters.append(f"{v_seg_labels[0]}null[v_aroll]")
        if mute_audio:
            # Inaudible -74 dB stereo dither ensures FFmpeg AAC encodes >96 kbps (~192 kbps) for Amazon SBV compliance while staying silent!
            filters.append(
                f"anoisesrc=color=white:r={audio_sr}:a=0.0002:d={max(0.5, total_dur):.3f},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[a_voice]"
            )
        else:
            filters.append(f"anullsrc=r={audio_sr}:cl=stereo:d={max(0.5, total_dur):.3f}[a_voice]")

    # 1b. Phrase-driven emphasis zoom-ins on important spoken moments (face-anchored punch_in / smooth push_in)
    zoom_items = [
        z for z in (project.get("zoom_track") or [])
        if float(z.get("end", 0.0)) > float(z.get("start", 0.0)) + 0.25
    ]
    aroll_stream = "[v_aroll]"
    if zoom_items:
        ax, ay = detect_creator_zoom_anchor(
            aroll_path,
            sample_t=float(zoom_items[0].get("start", 0.5)),
            canvas_w=width,
            canvas_h=height,
        )
        z_splits = ["[vz_base]"] + [f"[vz_s{i}]" for i in range(len(zoom_items))]
        filters.append(f"[v_aroll]split={len(z_splits)}{''.join(z_splits)}")
        z_cur = "[vz_base]"
        for zi, z in enumerate(zoom_items):
            z_s = max(0.0, float(z["start"]))
            z_e = min(total_dur, float(z["end"]))
            z_dur = max(0.25, z_e - z_s)
            z_scale = max(1.04, min(1.32, float(z.get("scale", 1.14))))
            z_style = str(z.get("style", "punch_in")).lower()
            z_clip_lbl = f"[vz_c{zi}]"
            z_out_lbl = f"[vz_out{zi}]"
            if z_style == "push_in":
                n_fr = max(2, int(round(z_dur * fps)))
                dz = z_scale - 1.0
                filters.append(
                    f"[vz_s{zi}]trim=start={z_s:.3f}:duration={z_dur:.3f},setpts=PTS-STARTPTS,"
                    f"scale={width * 2}:{height * 2}:flags=lanczos,"
                    f"zoompan=z='1+{dz:.4f}*min(1,on/{n_fr - 1})':"
                    f"x='max(0,min(iw-iw/zoom,iw*{ax:.3f}-(iw/zoom)*{ax:.3f}))':"
                    f"y='max(0,min(ih-ih/zoom,ih*{ay:.3f}-(ih/zoom)*{ay:.3f}))':"
                    f"d=1:s={width}x{height}:fps={fps},"
                    f"setsar=1,setpts=PTS-STARTPTS+{z_s:.3f}/TB,format=yuv420p{z_clip_lbl}"
                )
            else:
                # Crisp UGC emphasis punch-in: razor-sharp face-anchored Lanczos crop + scale
                cw = max(64, int(round(width / z_scale)))
                ch = max(64, int(round(height / z_scale)))
                cw -= cw % 2
                ch -= ch % 2
                cx = max(0, min(width - cw, int(round(ax * width - cw * ax))))
                cy = max(0, min(height - ch, int(round(ay * height - ch * ay))))
                filters.append(
                    f"[vz_s{zi}]trim=start={z_s:.3f}:duration={z_dur:.3f},setpts=PTS-STARTPTS+{z_s:.3f}/TB,"
                    f"crop={cw}:{ch}:{cx}:{cy},scale={width}:{height}:flags=lanczos,"
                    f"setsar=1,fps={fps},format=yuv420p{z_clip_lbl}"
                )
            filters.append(
                f"{z_cur}{z_clip_lbl}overlay=x=0:y=0:enable='between(t,{z_s:.3f},{z_e:.3f})':eof_action=pass{z_out_lbl}"
            )
            z_cur = z_out_lbl
        aroll_stream = z_cur

    # 2. Overlay B-roll clips onto aroll_stream
    split_indices = [
        idx for idx, (_, b) in enumerate(broll_input_map)
        if str(b.get("layout", "full")).lower() in ("split_top", "split_screen", "split")
    ]
    split_aroll_map: dict[int, str] = {}
    if split_indices:
        sp_outs = ["[v_aroll_main]"] + [f"[v_aroll_sp{i}]" for i in split_indices]
        filters.append(f"{aroll_stream}split={len(sp_outs)}{''.join(sp_outs)}")
        current_v = "[v_aroll_main]"
        for i in split_indices:
            split_aroll_map[i] = f"[v_aroll_sp{i}]"
    else:
        current_v = aroll_stream

    for idx, (in_i, b) in enumerate(broll_input_map):
        b_start = float(b["start"])
        b_end = float(b["end"])
        b_dur = max(0.2, b_end - b_start)
        b_off = max(0.0, float(b.get("clip_offset", 0.0)))
        layout = str(b.get("layout", "full")).lower()
        tr_type = b.get("transition", "fade")

        bv_lbl = f"[bv{idx}]"
        if layout in ("split_top", "split_screen", "split"):
            # UGC Split-Screen: TOP half = Product/B-Roll, BOTTOM half = auto-framed Creator Talking Head (0.0ms synced!)
            aroll_sp = split_aroll_map[idx]
            if height >= width:
                top_h = (height // 2) - ((height // 2) % 2)
                bot_h = height - top_h
                crop_y = detect_creator_split_crop_y(
                    aroll_path,
                    sample_t=(b_start + b_end) * 0.5,
                    canvas_w=width,
                    canvas_h=height,
                    bot_h=bot_h,
                )
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"scale={width}:{top_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={width}:{top_h},setsar=1,fps={fps},format=yuv420p[sp_top{idx}]"
                )
                filters.append(
                    f"{aroll_sp}trim=start={b_start:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"crop={width}:{bot_h}:0:{crop_y},setsar=1,fps={fps},format=yuv420p[sp_bot{idx}]"
                )
                seam = f"drawbox=x=0:y={top_h - 2}:w={width}:h=4:color=black@0.48:t=fill"
                stack_expr = f"[sp_top{idx}][sp_bot{idx}]vstack=inputs=2,{seam}"
            else:
                half_w = (width // 2) - ((width // 2) % 2)
                right_w = width - half_w
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"scale={half_w}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={half_w}:{height},setsar=1,fps={fps},format=yuv420p[sp_top{idx}]"
                )
                filters.append(
                    f"{aroll_sp}trim=start={b_start:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"scale={right_w}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={right_w}:{height},setsar=1,fps={fps},format=yuv420p[sp_bot{idx}]"
                )
                seam = f"drawbox=x={half_w - 2}:y=0:w=4:h={height}:color=black@0.48:t=fill"
                stack_expr = f"[sp_top{idx}][sp_bot{idx}]hstack=inputs=2,{seam}"

            if tr_type == "cut":
                filters.append(f"{stack_expr}{bv_lbl}")
            else:
                tr_d = min(0.18, b_dur * 0.25)
                filters.append(
                    f"{stack_expr},format=yuva420p,"
                    f"fade=t=in:st={b_start:.3f}:d={tr_d:.3f}:alpha=1,"
                    f"fade=t=out:st={max(b_start, b_end - tr_d):.3f}:d={tr_d:.3f}:alpha=1{bv_lbl}"
                )
            next_v = f"[v_ov{idx}]"
            filters.append(
                f"{current_v}{bv_lbl}overlay=x=0:y=0:enable='between(t,{b_start:.3f},{b_end:.3f})':eof_action=pass{next_v}"
            )
            current_v = next_v
        elif layout in ("pip_top", "pip_bottom", "card_center", "card_left", "card_right"):
            is_land = width > height
            if layout == "pip_top":
                pip_w, pip_h = (int(width * 0.38), int(height * 0.44)) if is_land else (int(width * 0.78), int(height * 0.44))
                ox, oy = (width - pip_w - int(width * 0.04), int(height * 0.08)) if is_land else ((width - pip_w) // 2, int(height * 0.11))
            elif layout == "pip_bottom":
                pip_w, pip_h = (int(width * 0.34), int(height * 0.38)) if is_land else (int(width * 0.56), int(height * 0.30))
                ox, oy = (width - pip_w - int(width * 0.04), int(height * 0.52)) if is_land else ((width - pip_w) // 2, int(height * 0.60))
            elif layout == "card_left":
                pip_w, pip_h = (int(height * 0.44 * 0.78), int(height * 0.44)) if is_land else (int(width * 0.405), int(height * 0.325))
                ox, oy = (int(width * 0.04), int(height * 0.46)) if is_land else (int(width * 0.0725), int(height * 0.585))
            elif layout == "card_right":
                pip_w, pip_h = (int(height * 0.44 * 0.78), int(height * 0.44)) if is_land else (int(width * 0.405), int(height * 0.325))
                ox, oy = (width - int(width * 0.04) - pip_w, int(height * 0.46)) if is_land else (int(width * 0.5225), int(height * 0.585))
            else:  # card_center (floating card over lower chest in 9:16, or clean side card in 16:9!)
                pip_w, pip_h = (int(height * 0.52 * 0.78), int(height * 0.52)) if is_land else (int(width * 0.43), int(height * 0.31))
                ox, oy = (int(width * 0.78) - pip_w // 2, int(height * 0.26)) if is_land else ((width - pip_w) // 2, int(height * 0.575))
            pip_w -= pip_w % 2
            pip_h -= pip_h % 2
            if tr_type == "cut" or is_explainer:
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"scale={pip_w}:{pip_h}:force_original_aspect_ratio=increase:flags=lanczos,crop={pip_w}:{pip_h},setsar=1,fps={fps},"
                    f"format=yuv420p{bv_lbl}"
                )
            else:
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"scale={pip_w}:{pip_h}:force_original_aspect_ratio=increase:flags=lanczos,crop={pip_w}:{pip_h},setsar=1,fps={fps},"
                    f"format=yuva420p,fade=t=in:st={b_start:.3f}:d=0.18:alpha=1,fade=t=out:st={max(b_start, b_end - 0.18):.3f}:d=0.18:alpha=1{bv_lbl}"
                )
            next_v = f"[v_ov{idx}]"
            filters.append(
                f"{current_v}{bv_lbl}overlay=x={ox}:y={oy}:enable='between(t,{b_start:.3f},{b_end:.3f})':eof_action=pass{next_v}"
            )
            current_v = next_v
        else:
            # Full-screen B-roll cutaway with brand-matched eased transitions (luxury fade/fadeblack, clinical wipe/fadewhite, tech/bold eased slide!)
            tr_d = min(max(0.14, float(b.get("transition_duration") or brand_tr_dur)), b_dur * 0.38)
            slide_expr = "0"
            if tr_type in ("slideleft", "wipeleft"):
                # Smooth quadratic Easy-Ease slide/wipe from right to left
                slide_expr = f"if(lt(t,{b_start + tr_d:.3f}),W*pow(1-(t-{b_start:.3f})/{tr_d:.3f},2),0)"
            elif tr_type == "slideright":
                slide_expr = f"if(lt(t,{b_start + tr_d:.3f}),-W*pow(1-(t-{b_start:.3f})/{tr_d:.3f},2),0)"

            if tr_type == "cut":
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"{sc_base}{bv_lbl}"
                )
            elif tr_type == "fadewhite":
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"{sc_base},fade=t=in:st={b_start:.3f}:d={tr_d:.3f}:color=white,"
                    f"format=yuva420p,fade=t=in:st={b_start:.3f}:d={tr_d*0.5:.3f}:alpha=1,"
                    f"fade=t=out:st={max(b_start, b_end - tr_d):.3f}:d={tr_d:.3f}:alpha=1{bv_lbl}"
                )
            elif tr_type == "fadeblack":
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"{sc_base},fade=t=in:st={b_start:.3f}:d={tr_d:.3f}:color=#071B3B,"
                    f"format=yuva420p,fade=t=in:st={b_start:.3f}:d={tr_d*0.65:.3f}:alpha=1,"
                    f"fade=t=out:st={max(b_start, b_end - tr_d):.3f}:d={tr_d:.3f}:alpha=1{bv_lbl}"
                )
            else:
                filters.append(
                    f"[{in_i}:v]trim=start={b_off:.3f}:duration={b_dur:.3f},setpts=PTS-STARTPTS+{b_start:.3f}/TB,"
                    f"{sc_base},format=yuva420p,"
                    f"fade=t=in:st={b_start:.3f}:d={tr_d:.3f}:alpha=1,"
                    f"fade=t=out:st={max(b_start, b_end - tr_d):.3f}:d={tr_d:.3f}:alpha=1{bv_lbl}"
                )
            next_v = f"[v_ov{idx}]"
            filters.append(
                f"{current_v}{bv_lbl}overlay=x='{slide_expr}':y=0:enable='between(t,{b_start:.3f},{b_end:.3f})':eof_action=pass{next_v}"
            )
            current_v = next_v

            # Scene-based background-removed talking-head commentary cutout flush at bottom corner over explanatory B-roll
            if idx in th_input_map:
                th_in, th_meta = th_input_map[idx]
                th_w = int(th_meta["width"])
                th_h = int(th_meta["height"])
                th_pos = str(th_meta.get("pos", "bottom_right")).lower()
                if th_pos == "bottom_left":
                    th_x = int(width * 0.015)
                elif th_pos == "bottom_center":
                    th_x = max(0, (width - th_w) // 2)
                else:  # bottom_right (default TikTok/Reels green-screen commentary corner)
                    th_x = max(0, width - th_w - int(width * 0.015))
                th_y = max(0, height - th_h)
                th_lbl = f"[thv{idx}]"
                th_out = f"[v_th{idx}]"
                if tr_type == "cut":
                    filters.append(
                        f"[{th_in}:v]setpts=PTS-STARTPTS+{b_start:.3f}/TB,fps={fps},format=rgba{th_lbl}"
                    )
                else:
                    th_fi = min(0.16, b_dur * 0.25)
                    filters.append(
                        f"[{th_in}:v]setpts=PTS-STARTPTS+{b_start:.3f}/TB,fps={fps},format=rgba,"
                        f"fade=t=in:st={b_start:.3f}:d={th_fi:.3f}:alpha=1,"
                        f"fade=t=out:st={max(b_start, b_end - th_fi):.3f}:d={th_fi:.3f}:alpha=1{th_lbl}"
                    )
                filters.append(
                    f"{current_v}{th_lbl}overlay=x={th_x}:y={th_y}:enable='between(t,{b_start:.3f},{b_end:.3f})':eof_action=pass{th_out}"
                )
                current_v = th_out

    # 2a. Optional raw Log / unpolished iPhone front-cam pass (applied BEFORE crisp TikTok stickers & captions!)
    if raw_phone_look:
        filters.append(f"{current_v}{_raw_iphone_video_filter(width, height, color_profile=color_profile)}[v_phone]")
        current_v = "[v_phone]"

    # 2b. Composite native sticker / HUD / animated text / luxury SBV cards
    for idx, (in_i, ov) in enumerate(overlay_input_map):
        o_start = float(ov["start"])
        o_end = float(ov["end"])
        o_dur = max(0.25, o_end - o_start)
        anim = str(ov.get("animate") or ("sbv_fade" if is_sbv else ("slide_up" if is_cut_video else ""))).lower()
        next_v = f"[v_stk{idx}]"
        if anim == "sbv_fade":
            # Blissta Amazon SBV cinema standard: subtle 6-frame (0.25s) fade-in, crisp cut out with the shot!
            fi = min(6.0 / float(fps), o_dur * 0.30)
            stk_a = f"[stka{idx}]"
            filters.append(
                f"[{in_i}:v]loop=-1:size=1:start=0,fps={fps},trim=duration={o_dur:.3f},"
                f"setpts=PTS-STARTPTS+{o_start:.3f}/TB,format=rgba,"
                f"fade=t=in:st={o_start:.3f}:d={fi:.3f}:alpha=1{stk_a}"
            )
            filters.append(
                f"{current_v}{stk_a}overlay=x=0:y=0:enable='between(t,{o_start:.3f},{o_end:.3f})':eof_action=pass{next_v}"
            )
        elif anim in ("slide_up", "fade", "fade_slide"):
            fi = min(0.28, o_dur * 0.35)
            fo = min(0.22, o_dur * 0.30)
            fo_st = max(o_start, o_end - fo)
            stk_a = f"[stka{idx}]"
            filters.append(
                f"[{in_i}:v]loop=-1:size=1:start=0,fps={fps},trim=duration={o_dur:.3f},"
                f"setpts=PTS-STARTPTS+{o_start:.3f}/TB,format=rgba,"
                f"fade=t=in:st={o_start:.3f}:d={fi:.3f}:alpha=1,"
                f"fade=t=out:st={fo_st:.3f}:d={fo:.3f}:alpha=1{stk_a}"
            )
            if anim in ("slide_up", "fade_slide"):
                dy = max(18, int(height * 0.032))
                y_expr = f"if(lt(t,{o_start + fi:.3f}),{dy}*pow(1-(t-{o_start:.3f})/{fi:.3f},2),0)"
            else:
                y_expr = "0"
            filters.append(
                f"{current_v}{stk_a}overlay=x=0:y='{y_expr}':enable='between(t,{o_start:.3f},{o_end:.3f})':eof_action=pass{next_v}"
            )
        else:
            filters.append(
                f"{current_v}[{in_i}:v]overlay=x=0:y=0:enable='between(t,{o_start:.3f},{o_end:.3f})':eof_action=repeat{next_v}"
            )
        current_v = next_v

    # 3. Burn in styled ASS subtitles (off by default in explainer_ugc and luxury Amazon sbv where clean serif cards carry copy!)
    default_burn = not (is_explainer or is_sbv)
    if captions and project.get("burn_subtitles", default_burn):
        ass_escaped = _escape_ffmpeg_filter_path(ass_path)
        filters.append(f"{current_v}ass='{ass_escaped}'[v_final]")
    else:
        filters.append(f"{current_v}null[v_final]")

    # 4. Audio mixing: Voice + SFX + Ducked BGM
    mix_inputs = ["[a_voice]"]

    if bgm_input_idx is not None:
        bgm_vol = max(0.02, min(1.0, float(bgm.get("volume", 0.22))))
        fade_out_st = max(0.0, total_dur - 1.2)
        # Vocal-pocket EQ (-3dB @ 2.5kHz) + 50Hz sub-cleanup lets voice sit cleanly on top without pumping
        bgm_pocket = ",highpass=f=50,equalizer=f=2500:t=q:w=1.0:g=-3.0" if has_aroll_audio else ""
        filters.append(
            f"[{bgm_input_idx}:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
            f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo{bgm_pocket},"
            f"volume={bgm_vol:.3f},afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.3f}:d=1.1[a_bgm_base]"
        )
        if bgm.get("ducking", True) and has_aroll_audio:
            filters.append("[a_voice]asplit=2[a_v_mix][a_v_sc]")
            mix_inputs = ["[a_v_mix]"]
            filters.append(
                "[a_bgm_base][a_v_sc]sidechaincompress=threshold=0.025:ratio=5:attack=40:release=350[a_bgm_ducked]"
            )
            mix_inputs.append("[a_bgm_ducked]")
        else:
            mix_inputs.append("[a_bgm_base]")

    for idx, (in_i, s) in enumerate(sfx_input_map):
        delay_ms = max(0, int(round(float(s.get("time", 0.0)) * 1000)))
        s_vol = max(0.05, min(1.5, float(s.get("volume", 0.5))))
        s_lbl = f"[asfx{idx}]"
        filters.append(
            f"[{in_i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={s_vol:.3f},adelay={delay_ms}|{delay_ms}{s_lbl}"
        )
        mix_inputs.append(s_lbl)

    if len(mix_inputs) > 1:
        filters.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=2:normalize=0,"
            f"alimiter=limit=0.84:level=false:attack=5:release=50[a_final]"
        )
    else:
        filters.append(f"{mix_inputs[0]}alimiter=limit=0.84:level=false:attack=5:release=50[a_final]")

    filter_script_str = ";\n".join(filters)
    filter_script_path = work_dir / "filter_complex.txt"
    filter_script_path.write_text(filter_script_str, encoding="utf-8")

    cmd.extend([
        "-/filter_complex",
        str(filter_script_path),
        "-map",
        "[v_final]",
        "-map",
        "[a_final]",
        "-t",
        f"{total_dur:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:a",
        "aac",
        "-ar",
        str(audio_sr),
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_path),
    ])

    report(18, "Rendering video timeline with FFmpeg...")

    ffmpeg_log = work_dir / "ffmpeg_render.log"
    with ffmpeg_log.open("w", encoding="utf-8") as err_file:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=err_file,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        time_re = re.compile(r"out_time_us=(\d+)")
        if proc.stdout:
            for line in proc.stdout:
                m = time_re.search(line)
                if m and total_dur > 0:
                    sec_done = int(m.group(1)) / 1_000_000.0
                    pct = min(96, max(20, int(20 + (sec_done / total_dur) * 76)))
                    report(pct, f"Encoding {sec_done:.1f}s / {total_dur:.1f}s...")

        proc.wait()

    if proc.returncode != 0 or not output_path.exists():
        err_tail = ffmpeg_log.read_text(encoding="utf-8", errors="replace")[-1500:] if ffmpeg_log.exists() else ""
        raise RuntimeError(f"FFmpeg render failed (code {proc.returncode}):\n{err_tail}")

    report(100, "Export complete!")
    return {
        "output_path": str(output_path),
        "duration": round(total_dur, 3),
        "size_bytes": output_path.stat().st_size,
        "rendered_at": time.time(),
    }

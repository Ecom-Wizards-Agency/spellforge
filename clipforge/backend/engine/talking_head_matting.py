"""Scene-based UGC Talking-Head Commentary Matting (background-removed creator cutout via RVM ONNX)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
from typing import Any

import cv2
import numpy as np

MATTING_MODEL_PATH = Path(__file__).resolve().parent.parent / "tools" / "matting" / "rvm_mobilenetv3_fp32.onnx"

_RVM_SESSION: Any = None


def is_talking_head_matting_available() -> bool:
    """Return True if rvm_mobilenetv3_fp32.onnx and onnxruntime are ready."""
    if not MATTING_MODEL_PATH.exists():
        return False
    try:
        import onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def _get_rvm_session():
    global _RVM_SESSION
    if _RVM_SESSION is not None:
        return _RVM_SESSION
    import onnxruntime as ort

    sess_opts = ort.SessionOptions()
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    _RVM_SESSION = ort.InferenceSession(
        str(MATTING_MODEL_PATH),
        sess_options=sess_opts,
        providers=["CPUExecutionProvider"],
    )
    return _RVM_SESSION


def _extract_synced_aroll_slice(
    aroll_path: Path,
    segments: list[dict],
    b_start: float,
    b_end: float,
    fps: int,
    out_slice_mp4: Path,
    source_override: Path | None = None,
    max_proc_width: int = 540,
) -> Path:
    """Extract the exact frame-locked silence-cut A-roll slice for timeline [b_start, b_end]."""
    dur_needed = max(1.0 / fps, b_end - b_start)
    scale_f = f"scale='min({max_proc_width},iw)':-2:flags=lanczos,fps={fps},format=yuv420p"

    if source_override and source_override.exists():
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-v", "error",
                "-stream_loop", "-1", "-i", str(source_override),
                "-t", f"{dur_needed:.6f}",
                "-vf", scale_f,
                "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
                str(out_slice_mp4),
            ],
            check=True,
        )
        return out_slice_mp4

    # Mirror renderer.py's exact frame-locked segment accumulation so lipsync has 0.0ms drift!
    enabled = [s for s in segments if s.get("enabled", True)]
    if not enabled:
        enabled = [{"source_start": b_start, "source_end": b_end}]

    pieces: list[tuple[float, float]] = []
    cur_t = 0.0
    for seg in enabled:
        s_start = float(seg["source_start"])
        s_end = float(seg["source_end"])
        raw_dur = max(1.0 / fps, s_end - s_start)
        n_frames = max(1, int(round(raw_dur * fps)))
        exact_dur = n_frames / float(fps)
        seg_t0 = cur_t
        seg_t1 = cur_t + exact_dur
        cur_t = seg_t1

        ov_t0 = max(b_start, seg_t0)
        ov_t1 = min(b_end, seg_t1)
        if ov_t1 > ov_t0 + (0.5 / fps):
            src_a = s_start + (ov_t0 - seg_t0)
            src_b = s_start + (ov_t1 - seg_t0)
            pieces.append((src_a, src_b))

    if not pieces:
        pieces = [(max(0.0, b_start), max(0.2, b_end))]

    filters: list[str] = []
    labels: list[str] = []
    for i, (sa, sb) in enumerate(pieces):
        p_dur = max(1.0 / fps, sb - sa)
        n_fr = max(1, int(round(p_dur * fps)))
        lbl = f"[thp{i}]"
        filters.append(
            f"[0:v]trim=start={sa:.6f},setpts=PTS-STARTPTS,{scale_f},trim=end_frame={n_fr},setpts=PTS-STARTPTS{lbl}"
        )
        labels.append(lbl)

    if len(labels) > 1:
        filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[vout]")
    else:
        filters.append(f"{labels[0]}null[vout]")

    fc = ";".join(filters)
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-v", "error",
            "-i", str(aroll_path),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
            str(out_slice_mp4),
        ],
        check=True,
    )
    return out_slice_mp4


def _keep_largest_person_component(alpha_u8: np.ndarray) -> np.ndarray:
    """Suppress isolated small background matte specks while preserving soft edges of the creator."""
    bin_mask = (alpha_u8 >= 38).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bin_mask, connectivity=8)
    if num_labels <= 2:
        return alpha_u8
    # Keep largest foreground component (+ any component >= 12% of largest, e.g. raised gesturing hand)
    areas = stats[1:, cv2.CC_STAT_AREA]
    max_area = int(areas.max()) if len(areas) else 0
    if max_area < 200:
        return alpha_u8
    keep = np.zeros_like(bin_mask)
    for lbl_idx in range(1, num_labels):
        if stats[lbl_idx, cv2.CC_STAT_AREA] >= max(180, int(max_area * 0.10)):
            keep[labels == lbl_idx] = 1
    # Slightly dilate keep mask so soft hair halo around the person isn't hard-clipped
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    keep_dil = cv2.dilate(keep, kernel, iterations=1)
    return (alpha_u8 * keep_dil).astype(np.uint8)


def extract_talking_head_cutout(
    aroll_path: Path | str,
    segments: list[dict],
    b_start: float,
    b_end: float,
    out_mov_path: Path | str,
    canvas_w: int,
    canvas_h: int,
    fps: int = 30,
    scale_ratio: float = 0.44,
    max_h_ratio: float = 0.34,
    source_override: str = "",
    soft_shadow: bool = True,
) -> dict[str, Any]:
    """Create a transparent RGBA talking-head commentary cutout .mov for a single UGC scene.

    Uses Robust Video Matting (rvm_mobilenetv3_fp32.onnx) with recurrent temporal memory so
    hair & shoulders never flicker, auto-frames chest-up anchored cleanly to the bottom edge,
    and outputs lossless RGBA PNG-in-MOV ready for FFmpeg overlay compositing.
    """
    if not is_talking_head_matting_available():
        raise RuntimeError(
            f"Talking-head matting model not found at {MATTING_MODEL_PATH}. "
            "Download rvm_mobilenetv3_fp32.onnx to enable background-removed talking-head cutouts."
        )

    aroll_p = Path(aroll_path)
    out_mov = Path(out_mov_path)
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    src_ov = Path(source_override) if (source_override and Path(source_override).exists()) else None

    with tempfile.TemporaryDirectory() as td:
        slice_mp4 = Path(td) / "th_slice.mp4"
        _extract_synced_aroll_slice(
            aroll_p,
            segments,
            b_start,
            b_end,
            fps=fps,
            out_slice_mp4=slice_mp4,
            source_override=src_ov,
            max_proc_width=540,
        )

        cap = cv2.VideoCapture(str(slice_mp4))
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open talking-head slice: {slice_mp4}")

        src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if src_w <= 0 or src_h <= 0:
            cap.release()
            raise RuntimeError("Talking-head slice has invalid dimensions.")

        sess = _get_rvm_session()
        rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
        ds_ratio = np.array([float(np.clip(512.0 / max(src_w, src_h), 0.38, 0.75))], dtype=np.float32)

        matted_frames: list[tuple[np.ndarray, np.ndarray]] = []
        bboxes: list[tuple[int, int, int, int]] = []

        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            inp = np.transpose(rgb, (2, 0, 1))[None, ...]  # [1, 3, H, W]

            fgr, pha, rec[0], rec[1], rec[2], rec[3] = sess.run(
                None,
                {
                    "src": inp,
                    "r1i": rec[0],
                    "r2i": rec[1],
                    "r3i": rec[2],
                    "r4i": rec[3],
                    "downsample_ratio": ds_ratio,
                },
            )
            # fgr: [1,3,H,W] in [0..1] color-decontaminated RGB; pha: [1,1,H,W] in [0..1]
            fgr_rgb = np.clip(np.transpose(fgr[0], (1, 2, 0)) * 255.0, 0, 255).astype(np.uint8)
            pha_f = np.clip((pha[0, 0] - 0.05) / 0.90, 0.0, 1.0)
            pha_u8 = (pha_f * 255.0).astype(np.uint8)
            pha_u8 = _keep_largest_person_component(pha_u8)

            ys, xs = np.where(pha_u8 >= 64)
            if len(xs) > 100:
                bboxes.append((int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())))
            matted_frames.append((fgr_rgb, pha_u8))

        cap.release()
        if not matted_frames:
            raise RuntimeError("No frames decoded from talking-head slice.")

        # Compute stable head-and-shoulders crop box across the scene (no crop jitter!)
        if bboxes:
            arr_b = np.array(bboxes, dtype=np.float32)
            px0 = int(np.percentile(arr_b[:, 0], 5))
            py0 = int(np.percentile(arr_b[:, 1], 5))
            px1 = int(np.percentile(arr_b[:, 2], 95))
            py1 = int(np.percentile(arr_b[:, 3], 98))
        else:
            px0, py0, px1, py1 = 0, 0, src_w - 1, src_h - 1

        pw = max(32, px1 - px0)
        ph = max(32, py1 - py0)
        pad_x = int(pw * 0.06)
        pad_top = int(ph * 0.07)

        cx0 = max(0, px0 - pad_x)
        cx1 = min(src_w, px1 + pad_x)
        cy0 = max(0, py0 - pad_top)
        cy1 = min(src_h, py1 + 2)

        crop_w = max(32, cx1 - cx0)
        crop_h = max(32, cy1 - cy0)
        # If source shot is full-body/mid-torso, tighten cleanly to chest-up commentary framing (~1.18 aspect)
        if crop_h > int(crop_w * 1.28):
            cy1 = min(src_h, cy0 + int(crop_w * 1.22))
            crop_h = max(32, cy1 - cy0)

        # Target overlay size on output canvas (flush to bottom corner, safe from center captions!)
        is_land = canvas_w > canvas_h
        eff_scale = scale_ratio if not is_land else min(scale_ratio, 0.27)
        target_w = int(round(canvas_w * eff_scale))
        target_h = int(round(target_w * (crop_h / float(crop_w))))
        max_h_px = int(round(canvas_h * (0.44 if is_land else max_h_ratio)))
        if target_h > max_h_px:
            target_h = max_h_px
            target_w = int(round(target_h * (crop_w / float(crop_h))))
        target_w = max(64, target_w - (target_w % 2))
        target_h = max(64, target_h - (target_h % 2))

        # Stream lossless RGBA frames directly into FFmpeg (PNG-in-MOV preserves crisp 8-bit alpha!)
        ff_proc = subprocess.Popen(
            [
                "ffmpeg", "-y", "-hide_banner", "-v", "error",
                "-f", "rawvideo",
                "-pix_fmt", "rgba",
                "-s", f"{target_w}x{target_h}",
                "-r", str(fps),
                "-i", "-",
                "-c:v", "png",
                "-pix_fmt", "rgba",
                str(out_mov),
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        assert ff_proc.stdin is not None
        for fgr_rgb, pha_u8 in matted_frames:
            sub_rgb = fgr_rgb[cy0:cy1, cx0:cx1]
            sub_a = pha_u8[cy0:cy1, cx0:cx1]
            interp = cv2.INTER_AREA if target_w < crop_w else cv2.INTER_CUBIC
            rs_rgb = cv2.resize(sub_rgb, (target_w, target_h), interpolation=interp)
            rs_a = cv2.resize(sub_a, (target_w, target_h), interpolation=interp)

            if soft_shadow:
                # Subtle silhouette separation halo so light clothing/hair never melts into bright diagrams
                sh_a = cv2.GaussianBlur(rs_a, (0, 0), sigmaX=7.0, sigmaY=7.0)
                sh_a_f = (sh_a.astype(np.float32) / 255.0) * 0.24
                fg_a_f = rs_a.astype(np.float32) / 255.0
                out_a_f = fg_a_f + sh_a_f * (1.0 - fg_a_f)
                safe_den = np.maximum(out_a_f, 1e-5)
                # Straight-alpha composite of foreground over subtle black shadow
                out_rgb = np.clip((rs_rgb.astype(np.float32) * fg_a_f[..., None]) / safe_den[..., None], 0, 255).astype(np.uint8)
                out_a = np.clip(out_a_f * 255.0, 0, 255).astype(np.uint8)
                rgba = np.dstack([out_rgb, out_a])
            else:
                rgba = np.dstack([rs_rgb, rs_a])

            ff_proc.stdin.write(rgba.tobytes())

        ff_proc.stdin.close()
        stderr_out = ff_proc.stderr.read().decode("utf-8", errors="replace") if ff_proc.stderr else ""
        rc = ff_proc.wait()
        if rc != 0 or not out_mov.exists():
            raise RuntimeError(f"FFmpeg RGBA talking-head cutout encode failed (rc={rc}): {stderr_out[-800:]}")

    return {
        "path": str(out_mov),
        "width": target_w,
        "height": target_h,
        "frames": len(matted_frames),
        "fps": fps,
    }


def detect_creator_split_crop_y(
    aroll_path: Path | str,
    sample_t: float,
    canvas_w: int,
    canvas_h: int,
    bot_h: int,
) -> int:
    """Detect the creator's head position on one sampled frame so the bottom split-screen pane
    always frames her head & shoulders cleanly with ~10% headroom (never chopping off the head)."""
    default_y = max(0, min(canvas_h - bot_h, int(round(canvas_h * 0.16))))
    if not is_talking_head_matting_available():
        return default_y

    try:
        with tempfile.TemporaryDirectory() as td:
            jpg = Path(td) / "probe.jpg"
            # Apply the same scale+crop geometry as renderer's _scale_crop_filter (downscaled 4x for speed!)
            pw = max(120, (canvas_w // 4) - ((canvas_w // 4) % 2))
            ph = max(160, (canvas_h // 4) - ((canvas_h // 4) % 2))
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, sample_t):.3f}",
                    "-i", str(aroll_path),
                    "-frames:v", "1",
                    "-vf", f"scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph}",
                    str(jpg),
                ],
                check=True,
            )
            bgr = cv2.imread(str(jpg))
            if bgr is None:
                return default_y
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            inp = np.transpose(rgb, (2, 0, 1))[None, ...]
            sess = _get_rvm_session()
            rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
            ds = np.array([0.75], dtype=np.float32)
            _, pha, *_ = sess.run(
                None,
                {"src": inp, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ds},
            )
            mask = (pha[0, 0] > 0.35).astype(np.uint8)
            ys = np.where(mask > 0)[0]
            if len(ys) < 80:
                return default_y
            y_head_norm = float(np.percentile(ys, 2)) / float(ph)
            # Leave ~14% of bot_h as clean headroom above the creator's hair (keeps center-seam captions off the hairline)
            crop_y = int(round(y_head_norm * canvas_h - bot_h * 0.14))
            return max(0, min(canvas_h - bot_h, crop_y))
    except Exception:
        return default_y


def detect_creator_zoom_anchor(
    aroll_path: Path | str,
    sample_t: float,
    canvas_w: int,
    canvas_h: int,
) -> tuple[float, float]:
    """Locate the creator's face/eye focus anchor (ax, ay in 0..1) so emphasis zoom-ins
    zoom cleanly into the speaker's face without ever cropping off the top of her head."""
    default_anchor = (0.50, 0.34 if canvas_h >= canvas_w else 0.38)
    if not is_talking_head_matting_available():
        return default_anchor

    try:
        with tempfile.TemporaryDirectory() as td:
            jpg = Path(td) / "zoom_probe.jpg"
            pw = max(120, (canvas_w // 4) - ((canvas_w // 4) % 2))
            ph = max(160, (canvas_h // 4) - ((canvas_h // 4) % 2))
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, sample_t):.3f}",
                    "-i", str(aroll_path),
                    "-frames:v", "1",
                    "-vf", f"scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph}",
                    str(jpg),
                ],
                check=True,
            )
            bgr = cv2.imread(str(jpg))
            if bgr is None:
                return default_anchor
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            inp = np.transpose(rgb, (2, 0, 1))[None, ...]
            sess = _get_rvm_session()
            rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
            ds = np.array([0.75], dtype=np.float32)
            _, pha, *_ = sess.run(
                None,
                {"src": inp, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ds},
            )
            mask = (pha[0, 0] > 0.35).astype(np.uint8)
            ys, xs = np.where(mask > 0)
            if len(ys) < 80:
                return default_anchor
            y_top = float(np.percentile(ys, 2))
            y_bot = float(np.percentile(ys, 98))
            person_h = max(20.0, y_bot - y_top)
            # Eyes/face sit ~22% below top of head; horizontal center of upper head slice
            head_band = mask[int(y_top):min(ph, int(y_top + person_h * 0.32)), :]
            _, hxs = np.where(head_band > 0)
            ax = float(np.median(hxs) / pw) if len(hxs) > 20 else 0.50
            ay = (y_top + person_h * 0.20) / float(ph)
            ax = max(0.36, min(0.64, ax))
            ay = max(0.22, min(0.48, ay))
            return (round(ax, 3), round(ay, 3))
    except Exception:
        return default_anchor

"""SpellForge Persistent Studio Memory, Reference Style Learner & Self-Growing Craft Knowledge Base."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .media_probe import probe_media

SKILL_MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"
STYLES_FILE = SKILL_MEMORY_DIR / "reference_styles.json"
PROJECTS_DIR = SKILL_MEMORY_DIR / "projects"
LESSONS_JSON = SKILL_MEMORY_DIR / "lessons.json"
KNOWLEDGE_MD = SKILL_MEMORY_DIR / "editing_knowledge.md"
REF_SHEETS_DIR = SKILL_MEMORY_DIR / "reference_sheets"


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    return s or "default"


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _ensure_dirs() -> None:
    SKILL_MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    REF_SHEETS_DIR.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Reference Style Learner (auto-extracts technical, pacing, color & audio DNA)
# ---------------------------------------------------------------------------

def _analyze_reference_media(media_path: Path, slug: str) -> dict[str, Any]:
    """Extract objective editing, pacing, color, audio DNA and a 6-frame visual storyboard from a reference."""
    _ensure_dirs()
    img_exts = {".jpg", ".jpeg", ".png", ".webp"}
    is_image = media_path.suffix.lower() in img_exts
    dna: dict[str, Any] = {"source_file": str(media_path), "media_kind": "image" if is_image else "video"}

    if is_image:
        im = Image.open(media_path).convert("RGB")
        w, h = im.size
        arr = np.asarray(im, dtype=np.float32)
        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        hsv = np.asarray(im.convert("HSV"), dtype=np.float32)
        dna.update({
            "resolution": f"{w}x{h}",
            "aspect": "9:16" if h > w * 1.3 else ("16:9" if w > h * 1.3 else "1:1"),
            "color_dna": {
                "mean_luma": round(float(luma.mean()), 1),
                "contrast_std": round(float(luma.std()), 1),
                "mean_saturation": round(float(hsv[:, :, 1].mean() / 255.0), 3),
                "shadow_p05": round(float(np.percentile(luma, 5)), 1),
                "highlight_p95": round(float(np.percentile(luma, 95)), 1),
                "warmth_r_minus_b": round(float((arr[:, :, 0] - arr[:, :, 2]).mean()), 1),
            },
        })
        return dna

    # Video reference analysis via ffprobe + FFmpeg scene detection + EBU R128 + 6-frame storyboard
    info = probe_media(media_path)
    w = int(info.get("width", 0) or 0)
    h = int(info.get("height", 0) or 0)
    dur = float(info.get("duration", 0.0) or 0.0)
    fps = round(float(info.get("fps", 30.0) or 30.0), 2)
    aspect = "9:16" if h > w * 1.3 else ("16:9" if w > h * 1.3 else ("4:5" if h > w else "1:1"))

    # Scene-cut cadence + loudness in one FFmpeg pass
    p = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(media_path),
            "-vf", "select='gt(scene,0.28)',showinfo",
            "-af", "ebur128=peak=true",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    err = p.stderr or ""
    cut_times = [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", err)]
    n_cuts = len(cut_times)
    avg_shot_sec = round(dur / max(1, n_cuts + 1), 2) if dur > 0 else 0.0
    hook_cuts_3s = len([t for t in cut_times if t <= 3.0])

    i_lufs = None
    tp_dbtp = None
    m_i = re.findall(r"\s+I:\s+([-\d.]+)\s+LUFS", err)
    if m_i:
        i_lufs = float(m_i[-1])
    m_tp = re.findall(r"\s+Peak:\s+([-\d.]+)\s+dBFS", err)
    if m_tp:
        tp_dbtp = float(m_tp[-1])

    # Extract 6 representative frames for color DNA + storyboard contact sheet
    dur_safe = max(0.5, dur)
    sample_ts = [
        min(0.15, dur_safe * 0.04),
        dur_safe * 0.16,
        dur_safe * 0.34,
        dur_safe * 0.52,
        dur_safe * 0.72,
        max(0.15, dur_safe * 0.90),
    ]
    frames: list[tuple[float, Image.Image]] = []
    lumas, stds, sats, p05s, p95s, warms = [], [], [], [], [], []
    with tempfile.TemporaryDirectory() as td:
        for idx, ts in enumerate(sample_ts):
            fp = Path(td) / f"r_{idx}.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.3f}", "-i", str(media_path), "-frames:v", "1", "-q:v", "3", str(fp)],
                check=False,
            )
            if fp.exists():
                im = Image.open(fp).convert("RGB")
                frames.append((ts, im))
                arr = np.asarray(im.resize((320, 180)), dtype=np.float32)
                lm = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
                hsv = np.asarray(im.resize((320, 180)).convert("HSV"), dtype=np.float32)
                lumas.append(float(lm.mean()))
                stds.append(float(lm.std()))
                sats.append(float(hsv[:, :, 1].mean() / 255.0))
                p05s.append(float(np.percentile(lm, 5)))
                p95s.append(float(np.percentile(lm, 95)))
                warms.append(float((arr[:, :, 0] - arr[:, :, 2]).mean()))

    sheet_path = REF_SHEETS_DIR / f"ref_{slug}_dna.jpg"
    sheet_saved = ""
    if frames:
        is_land = w >= h
        tw = 360 if is_land else 240
        th = int(round(tw * (h / max(1, w))))
        cols = 3
        rows_n = 2
        gap, pad = 12, 20
        sw = pad * 2 + cols * tw + (cols - 1) * gap
        sh = pad * 2 + 36 + rows_n * (th + 26) + gap
        sheet = Image.new("RGB", (sw, sh), (20, 22, 26))
        sd = ImageDraw.Draw(sheet)
        try:
            fh = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 16)
            fl = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
        except Exception:
            fh = fl = ImageFont.load_default()
        sd.text(
            (pad, 14),
            f"REFERENCE DNA: {slug} | {w}x{h} @ {fps}fps | {dur:.1f}s | {n_cuts} cuts (avg {avg_shot_sec}s/shot) | {i_lufs if i_lufs is not None else 'silent'} LUFS",
            fill=(238, 232, 218),
            font=fh,
        )
        for i, (ts, im) in enumerate(frames[:6]):
            r_i, c_i = divmod(i, cols)
            x = pad + c_i * (tw + gap)
            y = 50 + r_i * (th + 26 + gap)
            sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
            sd.text((x + 4, y + th + 4), f"Frame {i + 1} (t={ts:.2f}s)", fill=(224, 208, 160), font=fl)
        sheet.save(sheet_path, quality=92)
        sheet_saved = str(sheet_path)

    mean_sat = round(float(np.mean(sats)), 3) if sats else 0.0
    shadow_p05 = round(float(np.mean(p05s)), 1) if p05s else 0.0
    inferred_color_profile = "raw_log" if (mean_sat < 0.28 and shadow_p05 >= 14.0) else "none"
    audio_profile = "silent" if (not info.get("has_audio") or (i_lufs is not None and i_lufs <= -50.0)) else "voiced_or_music"

    dna.update({
        "resolution": f"{w}x{h}",
        "aspect": aspect,
        "fps": fps,
        "duration_sec": round(dur, 2),
        "pacing_dna": {
            "detected_cuts": n_cuts,
            "avg_shot_sec": avg_shot_sec,
            "hook_cuts_first_3s": hook_cuts_3s,
            "cut_timestamps": cut_times[:24],
        },
        "color_dna": {
            "mean_luma": round(float(np.mean(lumas)), 1) if lumas else 0.0,
            "contrast_std": round(float(np.mean(stds)), 1) if stds else 0.0,
            "mean_saturation": mean_sat,
            "shadow_p05": shadow_p05,
            "highlight_p95": round(float(np.mean(p95s)), 1) if p95s else 0.0,
            "warmth_r_minus_b": round(float(np.mean(warms)), 1) if warms else 0.0,
            "inferred_color_profile": inferred_color_profile,
        },
        "audio_dna": {
            "has_audio": bool(info.get("has_audio")),
            "profile": audio_profile,
            "integrated_lufs": i_lufs,
            "true_peak_dbtp": tp_dbtp,
        },
        "storyboard_sheet": sheet_saved,
    })
    return dna


def learn_reference_style(
    name: str,
    media_path: Path | str | None = None,
    mode: str = "",
    brand_style: str = "",
    color_profile: str = "",
    broll_layout: str = "",
    typography: str = "",
    transitions: str = "",
    audio_notes: str = "",
    visual_notes: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Analyze a reference video/image (if provided) and persist its reusable style blueprint."""
    _ensure_dirs()
    slug = _slugify(name)
    styles = _read_json(STYLES_FILE, {})
    existing = dict(styles.get(slug) or {})

    analyzed_dna = {}
    if media_path:
        mp = Path(media_path).resolve()
        if not mp.exists():
            raise FileNotFoundError(f"Reference file not found: {mp}")
        analyzed_dna = _analyze_reference_media(mp, slug)

    merged_tags = list(dict.fromkeys([*(existing.get("tags") or []), *(tags or [])]))
    entry = {
        "slug": slug,
        "name": name.strip(),
        "updated_at": _now_iso(),
        "mode": mode or existing.get("mode") or ("sbv" if analyzed_dna.get("aspect") == "16:9" and analyzed_dna.get("audio_dna", {}).get("profile") == "silent" else ("cut_video" if analyzed_dna.get("aspect") == "16:9" else "organic_ugc")),
        "brand_style": brand_style or existing.get("brand_style") or "auto",
        "color_profile": color_profile or existing.get("color_profile") or analyzed_dna.get("color_dna", {}).get("inferred_color_profile", "none"),
        "broll_layout": broll_layout or existing.get("broll_layout") or "auto",
        "typography": typography or existing.get("typography") or "",
        "transitions": transitions or existing.get("transitions") or "",
        "audio_notes": audio_notes or existing.get("audio_notes") or "",
        "visual_notes": visual_notes or existing.get("visual_notes") or "",
        "tags": merged_tags,
        "measured_dna": analyzed_dna or existing.get("measured_dna") or {},
    }
    styles[slug] = entry
    _write_json(STYLES_FILE, styles)
    return entry


# ---------------------------------------------------------------------------
# 2. Persistent Project & Brand Memory
# ---------------------------------------------------------------------------

def save_project_memory(
    project_name: str,
    brand_style: str = "",
    default_mode: str = "",
    color_profile: str = "",
    broll_layout: str = "",
    reference_style: str = "",
    voice_id: str = "",
    voice_anchor: str = "",
    palette: list[str] | None = None,
    compliance_rules: list[str] | None = None,
    note: str = "",
    deliverable: str = "",
) -> dict[str, Any]:
    """Create or incrementally update persistent memory for a brand/project."""
    _ensure_dirs()
    slug = _slugify(project_name)
    pf = PROJECTS_DIR / f"{slug}.json"
    mem = _read_json(pf, {
        "slug": slug,
        "project_name": project_name.strip(),
        "created_at": _now_iso(),
        "preferences": {},
        "brand_palette": [],
        "compliance_rules": [],
        "feedback_and_notes": [],
        "deliverables": [],
    })
    mem["project_name"] = project_name.strip() or mem.get("project_name", slug)
    mem["updated_at"] = _now_iso()

    prefs = dict(mem.get("preferences") or {})
    if brand_style:
        prefs["brand_style"] = brand_style
    if default_mode:
        prefs["default_mode"] = default_mode
    if color_profile:
        prefs["color_profile"] = color_profile
    if broll_layout:
        prefs["broll_layout"] = broll_layout
    if reference_style:
        prefs["reference_style"] = _slugify(reference_style)
    if voice_id:
        prefs["elevenlabs_voice_id"] = voice_id
    if voice_anchor:
        prefs["voice_anchor_path"] = voice_anchor
    mem["preferences"] = prefs

    if palette:
        mem["brand_palette"] = list(dict.fromkeys([*(mem.get("brand_palette") or []), *palette]))
    if compliance_rules:
        mem["compliance_rules"] = list(dict.fromkeys([*(mem.get("compliance_rules") or []), *compliance_rules]))
    if note and note.strip():
        notes = list(mem.get("feedback_and_notes") or [])
        if not any(n.get("note", "").strip().lower() == note.strip().lower() for n in notes):
            notes.append({"date": _now_iso(), "note": note.strip()})
        mem["feedback_and_notes"] = notes[-40:]
    if deliverable and deliverable.strip():
        dels = list(mem.get("deliverables") or [])
        if not any(d.get("path") == deliverable.strip() for d in dels):
            dels.append({"date": _now_iso(), "path": deliverable.strip()})
        mem["deliverables"] = dels[-30:]

    _write_json(pf, mem)
    return mem


# ---------------------------------------------------------------------------
# 3. Self-Growing Video & Ad Editing Knowledge Ledger
# ---------------------------------------------------------------------------

VALID_CATEGORIES = ("creative", "editing", "color", "design", "audio", "platform")


def _rebuild_knowledge_markdown(lessons: list[dict[str, Any]]) -> None:
    """Regenerate human-readable editing_knowledge.md grouped cleanly by senior craft discipline."""
    cat_titles = {
        "creative": "Creative Direction & Ad Hooks",
        "editing": "Senior Video Editing & Pacing",
        "color": "Senior Color Grading & Mastering",
        "design": "Typography, Layout & Motion Design",
        "audio": "Senior Sound Design & Voice Engineering",
        "platform": "Platform Specs & Compliance (Amazon SBV, TikTok, Reels, YouTube)",
    }
    lines = [
        "# SpellForge Self-Growing Video & Ad Editing Knowledge Base",
        "",
        f"*Auto-maintained craft ledger ({len(lessons)} verified lessons · last updated {_now_iso()}).*",
        "",
    ]
    for cat in VALID_CATEGORIES:
        cat_items = [l for l in lessons if l.get("category") == cat]
        if not cat_items:
            continue
        lines.append(f"## {cat_titles[cat]}")
        lines.append("")
        for item in cat_items:
            src = f" *(source: {item['source']}, {item['date']})*" if item.get("source") else f" *({item['date']})*"
            lines.append(f"- **{item['title']}:** {item['rule']}{src}")
        lines.append("")
    KNOWLEDGE_MD.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def learn_editing_lesson(
    category: str,
    title: str,
    rule: str,
    source: str = "studio_experience",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Persist a new deduplicated editing/ad-craft lesson into lessons.json and editing_knowledge.md."""
    _ensure_dirs()
    cat = category.strip().lower()
    if cat not in VALID_CATEGORIES:
        cat = "editing"

    lessons: list[dict[str, Any]] = _read_json(LESSONS_JSON, [])
    norm_title = re.sub(r"\s+", " ", title.strip().lower())
    entry = {
        "id": _slugify(f"{cat}_{title}")[:64],
        "category": cat,
        "title": title.strip(),
        "rule": rule.strip(),
        "source": source.strip(),
        "tags": list(dict.fromkeys([t.strip().lower() for t in (tags or []) if t.strip()])),
        "date": _now_iso(),
    }

    updated = False
    for i, existing in enumerate(lessons):
        if re.sub(r"\s+", " ", str(existing.get("title", "")).strip().lower()) == norm_title:
            lessons[i] = entry
            updated = True
            break
    if not updated:
        lessons.append(entry)

    _write_json(LESSONS_JSON, lessons)
    _rebuild_knowledge_markdown(lessons)
    return {"status": "updated" if updated else "added", "total_lessons": len(lessons), "lesson": entry}


# ---------------------------------------------------------------------------
# 4. Smart Context Recall (called at the start of any project)
# ---------------------------------------------------------------------------

def recall_studio_memory(
    project_query: str = "",
    style_query: str = "",
    topic_query: str = "",
) -> dict[str, Any]:
    """Recall matching project memory, saved reference styles, and relevant editing lessons."""
    _ensure_dirs()
    styles = _read_json(STYLES_FILE, {})
    lessons: list[dict[str, Any]] = _read_json(LESSONS_JSON, [])

    # Load all project files
    all_projects: dict[str, dict] = {}
    for pf in sorted(PROJECTS_DIR.glob("*.json")):
        data = _read_json(pf, {})
        if data:
            all_projects[pf.stem] = data

    matched_project = None
    if project_query:
        pq = _slugify(project_query)
        q_low = project_query.strip().lower()
        if pq in all_projects:
            matched_project = all_projects[pq]
        else:
            for k, v in all_projects.items():
                if pq in k or k in pq or q_low in str(v.get("project_name", "")).lower():
                    matched_project = v
                    break

    matched_style = None
    if style_query:
        sq = _slugify(style_query)
        s_low = style_query.strip().lower()
        if sq in styles:
            matched_style = styles[sq]
        else:
            for k, v in styles.items():
                hay = f"{k} {v.get('name', '')} {' '.join(v.get('tags') or [])}".lower()
                if sq in k or s_low in hay:
                    matched_style = v
                    break
    elif matched_project and matched_project.get("preferences", {}).get("reference_style"):
        ref_slug = matched_project["preferences"]["reference_style"]
        matched_style = styles.get(ref_slug)

    # Filter lessons by topic if provided; otherwise return compact summary of all lessons
    if topic_query:
        toks = set(re.findall(r"[a-z0-9]+", topic_query.lower()))
        scored = []
        for l in lessons:
            hay = f"{l.get('category', '')} {l.get('title', '')} {l.get('rule', '')} {' '.join(l.get('tags') or [])}".lower()
            sc = sum(2 if t in hay else 0 for t in toks)
            if sc > 0:
                scored.append((sc, l))
        scored.sort(key=lambda x: x[0], reverse=True)
        rel_lessons = [x[1] for x in scored[:12]]
    else:
        rel_lessons = lessons[-15:]

    return {
        "memory_dir": str(SKILL_MEMORY_DIR),
        "saved_projects": sorted(all_projects.keys()),
        "saved_reference_styles": [
            {"slug": k, "name": v.get("name", k), "mode": v.get("mode", ""), "brand_style": v.get("brand_style", "")}
            for k, v in sorted(styles.items())
        ],
        "matched_project": matched_project,
        "matched_reference_style": matched_style,
        "total_editing_lessons": len(lessons),
        "relevant_lessons": rel_lessons,
    }
